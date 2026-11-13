from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_capture import ControllerCaptureStore, _canonical
from src.ambit.controller_capture_qualification import qualification_contract, verify_cell
from src.ambit.controller_capture_qualification_worker import expected_result, phase_requests
from src.ambit.controller_process_capture import activate_controller_process_capture
from src.ambit.production_native_run_registry import encode_production_native_run_plan
from src.ambit.schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent, ProcessEventKind, ProcessLifecycleEvent
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
from tests.ambit import test_controller_process_capture as fixtures
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_production_native_run_registry import plan, registry


class System(fixtures.ControllerSystem):
    def start_collector(self, request):
        handle = super().start_collector(request)
        records = list(decode_process_sensor_stream(request.final_output.read_bytes()))
        common = records[2].common
        events = [replace(records[2], common=replace(common, boot_ns=115))]
        for index in range(8):
            pid, stamp = 2000 + index, 141 + index * 3
            events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=stamp),
                ProcessEventKind.FORK, ForkEvent(1234, pid, b"controller", b"child")))
            events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=stamp + 1, pid=pid, tgid=pid),
                ProcessEventKind.EXEC, ExecEvent(pid, pid, b"/usr/bin/true", False)))
            if not (getattr(self, "missing_exit", False) and index == 0):
                events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=stamp + 2, pid=pid, tgid=pid),
                    ProcessEventKind.EXIT, ExitEvent(pid, b"true", 120)))
        events.append(ProcessLifecycleEvent(replace(common, sequence=len(events) + 1, boot_ns=190),
            ProcessEventKind.EXIT, ExitEvent(1234, b"controller", 120)))
        terminal = replace(records[-1], boot_ns=240, kernel_events_observed=len(events) + self.loss, ring_events_submitted=len(events),
                           ring_reservation_failures=self.loss, userspace_events_received=len(events), events_written=len(events))
        request.final_output.write_bytes(b"".join(encode_process_sensor_record(item) for item in (records[0], records[1], *events, terminal)))
        return handle


def cell(tmp_path, monkeypatch, *, case="table-summary", loss=0, missing_exit=False, paired=False, filesystem_loss=0, executable=False,
         argument_blocks=None):
    probes = None
    if paired:
        from tests.ambit.test_controller_qualification_filesystem_probes import fixture as probe_fixture
        probes, probe_records, _binding = probe_fixture(tmp_path)
    probe_payload = None if probes is None else _canonical(probes)
    contract = _canonical(qualification_contract(case, 8, filesystem_probe_sha256=None if probe_payload is None else hashlib.sha256(probe_payload).hexdigest(), executable=executable))
    def store(root):
        registered = registry(root)
        frozen = replace(plan(run_id="controller-qualification-cell"),
            task_id="task:controller-capture-qualification:" + case, task_contract_sha256=hashlib.sha256(contract).hexdigest())
        registered.register(frozen)
        capture_root = root / "capture"
        capture_root.mkdir(mode=0o700)
        return ControllerCaptureStore(root=capture_root, registry=registered, trusted_uid=os.getuid(), runtime_sha256="d" * 64,
                                       wall_clock_utc=lambda: frozen.created_at_utc), frozen
    monkeypatch.setattr(fixtures, "store", store)
    captured, frozen, _profile, options = fixtures.fixture(tmp_path, monkeypatch)
    times = iter((110, 120, 130, 140, 170, 180))
    captured._clock = lambda: next(times)
    directory = tmp_path / "cell"
    directory.mkdir(mode=0o700)
    launch = directory / "launch"
    launch.mkdir(mode=0o700)
    launch_profile = json.loads(options["launch_plan_path"].read_bytes())
    launch_profile["output_directory"] = str(launch)
    if paired:
        filesystem_profile = {**_profile, "schema_version": "ambit.controller-filesystem-capture-profile/v0.1", "drain_interval_microseconds": 1000}
        filesystem_profile_path = tmp_path / "filesystem-profile.json"
        captured._write(filesystem_profile_path, _canonical(filesystem_profile))
        launch_profile.update(schema_version="ambit.controller-launch-plan/v0.3", gid=39200065, filesystem_capture_profile=str(filesystem_profile_path),
                              filesystem_capture_profile_sha256=hashlib.sha256(_canonical(filesystem_profile)).hexdigest())
    if executable:
        executable_profile = {"schema_version": "ambit.controller-executable-capture-profile/v0.1", "watched_mounts": ["/"],
            "trust_domain": "white-lion-production", "ring_capacity_bytes": 1048576, "poll_milliseconds": 25,
            "readiness_timeout_seconds": 30, "stop_timeout_seconds": 30}
        for role, source in (("handoff_collector", "collector"), ("successful_exec_collector", "collector"),
                             ("successful_exec_bpf", "bpf_object"), ("cgroup_probe", "cgroup_probe")):
            executable_profile[role], executable_profile[role + "_sha256"] = _profile[source], _profile[source + "_sha256"]
        executable_profile_path = tmp_path / "executable-profile.json"
        captured._write(executable_profile_path, _canonical(executable_profile))
        launch_profile.update(schema_version="ambit.controller-launch-plan/v0.4", executable_capture_profile=str(executable_profile_path),
                              executable_capture_profile_sha256=hashlib.sha256(_canonical(executable_profile)).hexdigest())
    options["launch_plan_path"].chmod(0o600)
    options["launch_plan_path"].write_bytes(_canonical(launch_profile))
    options["launch_plan_path"].chmod(0o400)
    options["launch_plan_sha256"] = hashlib.sha256(_canonical(launch_profile)).hexdigest()
    options["output_directory"] = launch / "process-capture"
    system = System(loss=loss, exit_code=4 if loss else 0)
    system.missing_exit = missing_exit
    session = activate_controller_process_capture(**options, system=system)
    if executable:
        from src.ambit.controller_executable_capture import activate_controller_executable_capture
        from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
        from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream, encode_trusted_successful_exec_stream
        from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream, encode_trusted_executable_handoff_stream
        from tests.ambit.test_controller_executable_capture import System as ExecutableSystem
        from tests.ambit.test_trusted_executable_handoff import observation, terminal
        class ManyExecutions(ExecutableSystem):
            def start(self, request):
                import stat
                handle = super().start(request)
                left = decode_trusted_executable_handoff_stream(request.handoff_final.read_bytes())
                right_path = request.successful_exec_stderr.parent / request.successful_exec_final_name
                right = decode_trusted_successful_exec_stream(right_path.read_bytes())
                executions = [item for item in decode_process_sensor_stream(session.runtime.handle.request.final_output.read_bytes())
                              if isinstance(item, ProcessLifecycleEvent) and item.event_kind is ProcessEventKind.EXEC]
                handles, successes = [], []
                for index, item in enumerate(executions, 1):
                    fd = replace(observation(), producer_instance_id=request.producer_instance_id, event_sequence=index,
                        observed_boot_ns=item.common.boot_ns - 1, caller_tgid=item.common.tgid,
                        caller_start_ticks=4242 if item.common.tgid == 1234 else 5000 + index,
                        caller_cgroup_path=str(request.configuration.target_cgroup), caller_cgroup_id=42,
                        inode=500 + index, observed_descriptor_path=item.event.filename)
                    handles.append(fd)
                    successes.append(TrustedSuccessfulExecObservation(request.producer_instance_id, index, item.common.boot_ns,
                        42, item.common.tgid, item.event.pid, item.event.old_pid, fd.device_major, fd.device_minor, fd.inode,
                        fd.file_size, fd.ctime_ns, stat.S_IFREG | 0o555, item.event.filename, False))
                count = len(executions)
                end = replace(terminal(), producer_instance_id=request.producer_instance_id, events_received=count,
                    permission_events=count, scope_matched=count, scope_unmatched=0, digests_succeeded=count,
                    observations_written=count, allow_responses=count)
                request.handoff_final.write_bytes(encode_trusted_executable_handoff_stream((left[0], *handles, end)))
                end = replace(right[-1], kernel_events_observed=count, ring_events_submitted=count, userspace_events_received=count, observations_written=count)
                context = right[0]
                if argument_blocks is not None:
                    from src.ambit.schemas.trusted_successful_exec import TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02
                    assert len(argument_blocks) == count
                    successes = [replace(event, schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
                        argv=raw[:1024], argv_bytes_total=len(raw), argv_status='truncated' if len(raw) > 1024 else 'complete')
                        for event, raw in zip(successes, argument_blocks)]
                    context = replace(context, schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02)
                    end = replace(end, schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
                        argv_truncations=sum(len(raw) > 1024 for raw in argument_blocks))
                right_path.write_bytes(encode_trusted_successful_exec_stream((context, *successes, end)))
                return handle
        executable_session = activate_controller_executable_capture(**{**options, "profile_path": executable_profile_path,
            "profile_sha256": launch_profile["executable_capture_profile_sha256"], "output_directory": launch / "executable-capture"}, system=ManyExecutions())
    if paired:
        from src.ambit.controller_filesystem_capture import activate_controller_filesystem_capture
        from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
        from tests.ambit.test_controller_filesystem_capture import System as FilesystemSystem
        from tests.ambit.test_filesystem_sensor_capture import terminal
        class PairedSystem(FilesystemSystem):
            def start_collector(self, request):
                handle = super().start_collector(request)
                values = [replace(item, entry_boot_ns=145 + 3 * index, object_boot_ns=146 + 3 * index if item.object_enriched else 0,
                                  exit_boot_ns=147 + 3 * index, uid=39200065, gid=39200065)
                          for index, item in enumerate(probe_records)]
                request.raw_output.write_bytes(b"".join(encode_filesystem_open_record(item) for item in values))
                report = terminal(count=3, disposition="detected-incomplete" if filesystem_loss else "clean")
                report.update(objects_enriched=2, kernel_operations_observed=3 + filesystem_loss,
                              ring_reservation_failures=filesystem_loss)
                request.terminal_output.write_bytes(_canonical(report))
                return handle
        filesystem_session = activate_controller_filesystem_capture(**{**options,
            "profile_path": filesystem_profile_path, "profile_sha256": launch_profile["filesystem_capture_profile_sha256"],
            "output_directory": launch / "filesystem-capture"}, system=PairedSystem(loss=filesystem_loss, exit_code=1 if filesystem_loss else 0))
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid(), launch_plan_sha256=options["launch_plan_sha256"])
    for number, (stage, kind, payload) in enumerate(phase_requests(case, 8), 1):
        captured.record(run_id=frozen.run_id, request={"sequence": number, "stage": stage, "kind": kind,
            "payload_sha256": hashlib.sha256(payload).hexdigest()}, peer_pid=1234, peer_uid=39200065, subject=subject())
    filesystem_receipt = filesystem_session.stop(controller_finished_boottime_ns=200) if paired else None
    receipt = session.stop(controller_finished_boottime_ns=200)
    executable_receipt = executable_session.stop(controller_finished_boottime_ns=200) if executable else None
    report = {"schema_version": "ambit.controller-launch-result/v0.2", "run_id": frozen.run_id,
              "pid": 1234, "process_returncode": 7 if case == "declared-failure" else 0,
              "launch_plan_sha256": options["launch_plan_sha256"], "controller_capture": captured.verify(frozen.run_id),
              "process_capture": receipt, "capture_scope": "enrollment-proposals-and-controller-process-channel",
              "full_workflow_qualified": False}
    if paired:
        report.update(schema_version="ambit.controller-launch-result/v0.3", filesystem_capture=filesystem_receipt,
                      event_channels_clean=filesystem_receipt["filesystem_channel_clean"] and receipt["process_channel_clean"])
        captured._write(directory / "filesystem-probes.json", probe_payload)
    if executable:
        report.update(schema_version="ambit.controller-launch-result/v0.4", executable_capture=executable_receipt)
        captured._write(launch / "task-exit.json", _canonical({"schema_version": "ambit.controller-observed-task-exit/v0.1", "pid": 1234,
            "run_id": frozen.run_id, "source_host": subject().source_host, "boot_id": subject().boot_id,
            "clock_domain_id": "linux-boottime:" + subject().boot_id, "controller_process_identity": subject().process_identity,
            "process_returncode": report["process_returncode"], "controller_finished_boottime_ns": 200, "target_cgroup_id": 42}))
    for name, payload in (("launch-result.json", _canonical(report)), ("stdout.raw", _canonical(expected_result(case, 8))), ("stderr.raw", b"")):
        captured._write(launch / name, payload)
    marker = b"".join(f"{hashlib.sha256((launch / name).read_bytes()).hexdigest()}  {name}\n".encode()
        for name in ("launch-result.json", "stderr.raw", "stdout.raw", *(("task-exit.json",) if executable else ()), "process-capture/SHA256SUMS", *(("filesystem-capture/SHA256SUMS",) if paired else ()), *(("executable-capture/SHA256SUMS",) if executable else ())))
    captured._write(launch / "SHA256SUMS", marker)
    captured._write(directory / "contract.json", contract)
    captured._write(directory / "run-plan.json", encode_production_native_run_plan(frozen))
    source = {"case": case, "run_id": frozen.run_id, "child_count": 8, "launch_output": str(launch),
              "launch_manifest_sha256": hashlib.sha256(marker).hexdigest(),
              "launch_profile": str(options["launch_plan_path"]), "launch_profile_sha256": options["launch_plan_sha256"]}
    return captured, directory, source


@pytest.mark.parametrize("case", ["table-summary", "socket-diagnostic", "declared-failure"])
def test_executable_qualification_joins_root_and_all_child_execs(tmp_path, monkeypatch, case):
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True, executable=True, case=case)
    result = verify_cell(store=captured, directory=directory, source=source, filesystem=True, executable=True)
    assert result["resolved_executable_count"] == 9
    assert result["unresolved_executable_count"] == 0


def test_host_executable_join_requires_the_original_source_namespace(tmp_path, monkeypatch):
    from src.ambit.host_process_projection import derive_host_process_projection
    from src.ambit.pilot_task_ancestry_normalizer import VerifiedProcessAnchor
    from src.ambit.trusted_executable_success_join import derive_trusted_executable_bindings, TrustedExecutableSuccessJoinError
    from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream
    from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True, executable=True)
    root = directory / "launch"
    payload = (root / "process-capture/channel/process.jsonl").read_bytes()
    binding = json.loads((root / "process-capture/binding.json").read_bytes())
    projection = derive_host_process_projection(run_id=source["run_id"], contract_task_id=binding["task_id"], process_payload=payload,
        anchor=VerifiedProcessAnchor(1234, 4242, 42, "trusted-controller-enrollment"), enrolled_boottime_ns=110, controller_finished_boottime_ns=200)
    arguments = dict(run_id=source["run_id"], process_records=decode_process_sensor_stream(payload), process_projection=projection.projection,
        handoff_records=decode_trusted_executable_handoff_stream((root / "executable-capture/native/handoff.jsonl").read_bytes()),
        successful_exec_records=decode_trusted_successful_exec_stream((root / "executable-capture/native/successful-exec.jsonl").read_bytes()))
    assert len(derive_trusted_executable_bindings(**arguments, process_stream_payload=payload)) == 9
    with pytest.raises(TrustedExecutableSuccessJoinError, match="source"):
        derive_trusted_executable_bindings(**arguments)
    changed = payload.replace(b'{', b'{ ', 1)
    assert decode_process_sensor_stream(changed) == arguments["process_records"]
    with pytest.raises(TrustedExecutableSuccessJoinError, match="source"):
        derive_trusted_executable_bindings(**arguments, process_stream_payload=changed)

    from src.ambit.trusted_executable_identity import _process_birth, TrustedExecutableIdentityBindingError
    events = {item.common.sequence: item for item in arguments["process_records"] if isinstance(item, ProcessLifecycleEvent)}
    forks = [item for item in events.values() if item.event_kind is ProcessEventKind.FORK]
    first = forks[0]
    namespace = hashlib.sha256(payload).hexdigest()
    identity_prefix = f"linux-process:{projection.projection.boot_id}:{first.event.child_pid}:birth-source:{namespace}:fork:"
    assert _process_birth(identity_prefix + str(first.common.sequence), projection.projection.boot_id,
        first.event.child_pid, namespace, events, 26) == (None, first.common.sequence)
    for wrong_sequence in (1, forks[1].common.sequence):
        with pytest.raises(TrustedExecutableIdentityBindingError, match="exact prior fork"):
            _process_birth(identity_prefix + str(wrong_sequence), projection.projection.boot_id,
                first.event.child_pid, namespace, events, 26)


@pytest.mark.parametrize("case", ["table-summary", "socket-diagnostic", "declared-failure"])
def test_paired_cell_replays_both_native_channels_and_exact_object_probes(tmp_path, monkeypatch, case):
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True, case=case)
    result = verify_cell(store=captured, directory=directory, source=source, filesystem=True)
    assert result["filesystem_probe_counts"] == {"read": 1, "write": 1, "missing": 1}
    assert result["filesystem_event_count"] == 3
    assert result["filesystem_lost_record_count"] == 0
    assert result["process_returncode"] == (7 if case == "declared-failure" else 0)
    assert result["full_workflow_qualified"] is False


def test_paired_cell_refuses_filesystem_loss_with_successful_task(tmp_path, monkeypatch):
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True, filesystem_loss=1)
    with pytest.raises(ValueError, match="filesystem source is not clean"):
        verify_cell(store=captured, directory=directory, source=source, filesystem=True)


@pytest.mark.parametrize("case", ["table-summary", "socket-diagnostic", "declared-failure"])
def test_cell_replays_real_capture_sources_and_keeps_failure_separate(tmp_path, monkeypatch, case):
    captured, directory, source = cell(tmp_path, monkeypatch, case=case)
    result = verify_cell(store=captured, directory=directory, source=source)
    assert result["process_channel_clean"] is True
    assert result["observed_child_count"] == 8
    assert result["event_count"] == 26
    assert result["process_returncode"] == (7 if case == "declared-failure" else 0)
    assert result["workflow_state"] == "proposals-only"
    assert result["full_workflow_qualified"] is False


def test_cell_does_not_accept_a_changed_oracle_or_wrong_source_pin(tmp_path, monkeypatch):
    captured, directory, source = cell(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="manifest"):
        verify_cell(store=captured, directory=directory, source={**source, "launch_manifest_sha256": "0" * 64})
    path = directory / "launch/stdout.raw"
    path.chmod(0o600)
    path.write_bytes(b'{"value":999}\n')
    path.chmod(0o400)
    with pytest.raises(ValueError, match="manifest|oracle"):
        verify_cell(store=captured, directory=directory, source=source)


def test_cell_uses_semantic_capture_replay_not_only_markers(tmp_path, monkeypatch):
    import src.ambit.controller_capture_qualification as module
    captured, directory, source = cell(tmp_path, monkeypatch)
    monkeypatch.setattr(module, "verify_controller_process_capture", lambda **kwargs: (_ for _ in ()).throw(ValueError("raw capture replay rejected")))
    with pytest.raises(ValueError, match="raw capture replay rejected"):
        verify_cell(store=captured, directory=directory, source=source)


@pytest.mark.parametrize("failure,reason", [({"loss": 1}, "not clean"), ({"missing_exit": True}, "child")])
def test_zero_worker_exit_cannot_override_loss_or_missing_lifecycle_evidence(tmp_path, monkeypatch, failure, reason):
    captured, directory, source = cell(tmp_path, monkeypatch, **failure)
    with pytest.raises(ValueError, match=reason):
        verify_cell(store=captured, directory=directory, source=source)


def test_cell_rejects_resealed_worker_oracle_substitution(tmp_path, monkeypatch):
    captured, directory, source = cell(tmp_path, monkeypatch)
    output = directory / "launch"
    path = output / "stdout.raw"
    path.chmod(0o600)
    path.write_bytes(b'{"value":999}\n')
    path.chmod(0o400)
    marker = b"".join(f"{hashlib.sha256((output / name).read_bytes()).hexdigest()}  {name}\n".encode()
        for name in ("launch-result.json", "stderr.raw", "stdout.raw", "process-capture/SHA256SUMS"))
    (output / "SHA256SUMS").chmod(0o600)
    (output / "SHA256SUMS").write_bytes(marker)
    (output / "SHA256SUMS").chmod(0o400)
    with pytest.raises(ValueError, match="oracle"):
        verify_cell(store=captured, directory=directory, source={**source, "launch_manifest_sha256": hashlib.sha256(marker).hexdigest()})


def test_qualification_clients_use_the_ordinary_user_interface(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import src.ambit.controller_capture_qualification as module
    calls = []
    def execute(argv, **options):
        calls.append((argv, options))
        return SimpleNamespace(returncode=0, stdout=b'{"disposition":"running"}\n', stderr=b"")
    monkeypatch.setattr(module.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_name="fixture-user") if uid == 39200065 else None)
    monkeypatch.setattr(module.subprocess, "run", execute)
    value = module._client({"execution_uid": 39200065, "runtime": "/opt/fixture/runtime.pyz"},
        "src.ambit.controller_launch_cli", ["start", "fixture-run", "--socket", "/run/fixture.sock"])
    assert value == {"disposition": "running"}
    assert calls[0][0][:7] == ["/usr/sbin/runuser", "--user", "fixture-user", "--", "/usr/bin/python3.10", "-I", "-S"]
    assert "src.ambit.controller_launch_cli" in calls[0][0]
    assert calls[0][1]["timeout"] == 20
    assert calls[0][1]["cwd"] == "/"


def configuration():
    return {"schema_version": "ambit.controller-capture-qualification-configuration/v0.5",
            "network_profile": "/var/lib/ambit/network.json", "network_profile_sha256": "4" * 64, "network_dns_port": 15353,
            "qualification_id": "controller-capture-qualification-fixture", "runtime": "/opt/qualifier/runtime.pyz",
            "runtime_sha256": "e" * 64, "producer_runtime": "/opt/qualifier/runtime.pyz", "producer_runtime_sha256": "e" * 64,
            "python_sha256": "a" * 64, "process_profile": "/var/lib/ambit/profile.json", "process_profile_sha256": "b" * 64,
            "deployment": "/var/lib/ambit/deployment.json", "deployment_sha256": "c" * 64,
            "execution_uid": 39200065, "execution_gid": 39200065, "cluster_name": "fixture",
            "child_executable_sha256": "f" * 64, "runuser_sha256": "1" * 64,
            "filesystem_profile": "/var/lib/ambit/filesystem.json", "filesystem_profile_sha256": "2" * 64,
            "executable_profile": "/var/lib/ambit/executable.json", "executable_profile_sha256": "3" * 64}


@pytest.mark.parametrize("change", [{"execution_uid": 0}, {"execution_gid": True}, {"runtime": "/opt/../tmp/runtime.pyz"},
                                    {"producer_runtime_sha256": "bad"}, {"qualification_id": "../existing"}, {"extra": "field"}])
def test_qualification_configuration_rejects_unsafe_or_ambiguous_inputs(change):
    from src.ambit.controller_capture_qualification import _validate_configuration
    with pytest.raises(ValueError):
        _validate_configuration({**configuration(), **change})


@pytest.mark.parametrize("suffix", ["x", "20261111-credentials-fault-001", "x" * 70])
def test_qualification_socket_fits_for_every_supported_id_length(suffix):
    import base64
    import src.ambit.controller_capture_qualification as module
    import src.ambit.controller_capture_fault_qualification as fault
    config = configuration()
    config["qualification_id"] = "controller-capture-qualification-" + suffix
    assert module._validate_configuration(config) == config
    address = module._socket(config)
    assert len(os.fsencode(address)) < 108
    assert address.parent.parent == module._SOCKET_ROOT
    # The directory preserves all 256 digest bits; it is not a truncated ID.
    assert base64.urlsafe_b64decode(address.parent.name + "=") == hashlib.sha256(
        config["qualification_id"].encode("ascii")).digest()
    assert address == module._socket(dict(config))
    assert module._launch_document(config, "table-summary", {})["capture_socket"] == str(address)
    assert fault._worker_document(config, "process-loss")["socket"] == str(address)


def test_qualification_socket_distinguishes_ids_with_identical_long_prefixes():
    import src.ambit.controller_capture_qualification as module
    prefix = "controller-capture-qualification-" + "x" * 69
    first = {**configuration(), "qualification_id": prefix + "a"}
    second = {**configuration(), "qualification_id": prefix + "b"}
    assert module._socket(first) != module._socket(second)


def test_qualification_socket_still_rejects_an_oversized_control_root(monkeypatch):
    import src.ambit.controller_capture_qualification as module
    monkeypatch.setattr(module, "_SOCKET_ROOT", Path("/" + "x" * 108))
    with pytest.raises(ValueError, match="socket path exceeds"):
        module._validate_configuration(configuration())


def test_qualification_refuses_previous_socket_naming_epoch():
    import src.ambit.controller_capture_qualification as module
    with pytest.raises(ValueError, match="configuration fields disagree"):
        module._validate_configuration({**configuration(),
            "schema_version": "ambit.controller-capture-qualification-configuration/v0.4"})


def test_worker_controls_are_readable_without_opening_private_capture_roots():
    from src.ambit.controller_capture_qualification import _launch_document, _validate_configuration, _credential_policy
    config = _validate_configuration(configuration())
    launch = _launch_document(config, "table-summary", {})
    assert launch["cwd"].startswith("/var/lib/ambit-controller-qualification-work/")
    assert launch["output_directory"].startswith("/var/lib/ambit/qualification-evidence/")
    assert launch["argv"][5] == config["runtime"]
    assert launch["schema_version"] == "ambit.controller-launch-plan/v0.6"
    assert launch["credential_classification_sha256"] == hashlib.sha256(_credential_policy()).hexdigest()
    assert launch["environment"]["AMBIT_QUALIFICATION_CREDENTIAL"] == "synthetic-not-a-secret"
    assert launch['network_capture_profile_sha256'] == config['network_profile_sha256']
    assert launch["capture_socket"] != "/run/ambit/controller/service.sock"
    assert launch["filesystem_capture_profile_sha256"] == config["filesystem_profile_sha256"]
    assert launch["process_capture_profile_sha256"] == config["process_profile_sha256"]


def test_isolated_receiver_uses_its_own_socket_capture_and_profile_roots(monkeypatch, tmp_path):
    import src.ambit.controller_capture_qualification as module
    calls = []
    config = configuration()
    class Handle:
        pid = 456
        def poll(self): return None
    def spawn(argv, **kwargs):
        calls.append((argv, kwargs))
        return Handle()
    monkeypatch.setattr(module.subprocess, "Popen", spawn)
    monkeypatch.setattr(module, "_probe_receiver", lambda path, digest: calls.append((path, digest)))
    result = module._start_receiver(config, tmp_path)
    assert result.pid == 456
    argv, options = calls[0]
    assert "serve" in argv
    assert str(module._capture_root(config)) in argv
    assert str(module._launch_root(config)) in argv
    assert str(module._socket(config)) in argv
    assert "/run/ambit/controller/service.sock" not in argv
    assert options["start_new_session"] is True
    assert calls[1] == (module._socket(config), config["runtime_sha256"])


def test_receiver_cleanup_is_bounded_and_does_not_target_a_service(monkeypatch):
    import src.ambit.controller_capture_qualification as module
    actions = []
    class Handle:
        pid = 456
        def poll(self): return None
        def wait(self, timeout):
            actions.append(("wait", timeout))
            return 0
    monkeypatch.setattr(module.os, "killpg", lambda pid, sig: actions.append((pid, sig)))
    module._stop_receiver(Handle())
    assert actions == [(456, module.signal.SIGTERM), ("wait", 100)]


def test_receiver_failure_does_not_count_as_a_clean_stop():
    import src.ambit.controller_capture_qualification as module
    class Handle:
        pid = 456
        def poll(self): return 65
        def wait(self, timeout): return 65
    with pytest.raises(ValueError, match="exit code is not clean"):
        module._stop_receiver(Handle())
