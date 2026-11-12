"""Real reader-overflow and receiver-interruption engineering qualification.

Signals target lifetime-pinned processes of an isolated receiver. No terminal
counters or successful sensor records are synthesized, repaired or rewritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import stat
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from . import controller_capture_qualification as base
from .captured_controller import CapturedController, ControllerProposalSink
from .controller_capture import ControllerCaptureStore, _canonical, _subject
from .controller_capture_fault_controls import PinnedProcess, clock, stat_fields, validate_collector, verify_pause_evidence
from .controller_capture_linux import observe_controller_process
from .controller_capture_transport import ControllerCaptureClient
from .controller_capture_launcher_linux import _controller_scope_populated, _terminate_controller_scope
from .controller_filesystem_capture import verify_controller_filesystem_capture
from .controller_executable_capture import verify_controller_executable_capture
from .controller_network_capture import verify_controller_network_capture
from .controller_credential_lifecycle import verify_controller_credential_lifecycle, verify_controller_credential_prefix
from .controller_network_fault_cells import NETWORK_LOSS_CASES, assess_network_loss, stress_network
from .controller_network_collector_exit import EXIT_CASES, inject_exit, verify_exit
from . import controller_credential_fault_qualification as credential_fault
from .schemas.network_sensor_records import NetworkSensorContext
from .network_dynamic_runtime import decode_dynamic_network_configuration, ROLES
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .controller_process_capture import _manifest, verify_controller_process_capture, _launch_source
from .controller_qualification_filesystem_probes import PROBE_BYTES, _identity
from .production_native_run_evidence import _file
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunPlan, ProductionNativeRunAttempt, ProductionNativeRunRegistry, encode_production_native_run_plan
from .schemas.process_sensor_records import ProcessSensorContext, ProcessLifecycleEvent, ProcessEventKind
from .schemas.filesystem_sensor_records import FilesystemSensorContext
from .schemas.state_change_records import WorkflowStageV02
from .storage.jsonl_process_sensor_records import decode_process_sensor_record_line, decode_process_sensor_stream
from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record


CASES = ("process-loss", "filesystem-loss", *NETWORK_LOSS_CASES, *EXIT_CASES, credential_fault.CASE, "receiver-interruption")
_SCHEMA = "ambit.controller-capture-fault-qualification/v0.7"
_MODULE = "src.ambit.controller_capture_fault_qualification"
_ITERATIONS = {"process-loss": 4096, "filesystem-loss": 8192, "receiver-interruption": 0}
_ITERATIONS.update({case: 20000 for case in NETWORK_LOSS_CASES})
_ITERATIONS.update({case: 0 for case in EXIT_CASES})
_ITERATIONS[credential_fault.CASE] = 0


def fault_contract(case: str) -> dict[str, object]:
    if case not in CASES:
        raise ValueError("fault qualification case is unsupported")
    return {"schema_version": "ambit.controller-capture-fault-contract/v0.1", "case": case,
            "task_id": "task:controller-capture-fault:" + case, "iterations": _ITERATIONS[case],
            "injection": ("terminate-owned-receiver" if case == "receiver-interruption"
                          else "make-unsealed-credential-policy-owner-writable" if case == credential_fault.CASE
                          else "kill-" + EXIT_CASES[case] + "-collector" if case in EXIT_CASES
                          else "pause-" + case.split("-")[0] + "-reader"),
            "slurm_submissions": 0, "scientific_measurement": False}


def expected_worker_result(case: str) -> dict[str, object]:
    return {"case": case, "iterations": fault_contract(case)["iterations"], "task_outcome": "succeeded"}


def _verify_requests(case: str, records: list[dict[str, object]]) -> None:
    requests = (("prepare", "begin-tool", {"action": "await-injection"}), ("prepare", "end-tool", {"released": True}),
                ("execute", "begin-tool", fault_contract(case)), ("execute", "end-tool", expected_worker_result(case)),
                ("terminal-success", "terminal", expected_worker_result(case)))
    expected = (requests[:2] if case == credential_fault.CASE else
                requests[:1] if case == "receiver-interruption" or case in EXIT_CASES else requests)
    if len(records) != len(expected):
        raise ValueError("fault proposal coverage disagrees")
    for record, (stage, kind, payload) in zip(records, expected):
        request = record["request"]
        if (request["stage"], request["kind"], request["payload_sha256"]) != (stage, kind, base._sha(_canonical(payload))):
            raise ValueError("fault proposal request disagrees with the frozen cell")


def workload(case: str, capture: ControllerProposalSink, ready: Callable[[], None], stress: Callable[[], None],
             drain: Callable[[], None]) -> dict[str, object]:
    controller = CapturedController(capture)
    controller.execute(stage=WorkflowStageV02.PREPARE, request=_canonical({"action": "await-injection"}),
                       action=ready, encode_result=lambda value: _canonical({"released": True}))
    def action() -> dict[str, object]:
        stress()
        drain()
        return expected_worker_result(case)
    result = controller.execute(stage=WorkflowStageV02.EXECUTE, request=_canonical(fault_contract(case)), action=action, encode_result=_canonical)
    controller.finish(stage=WorkflowStageV02.TERMINAL_SUCCESS, declaration=_canonical(result))
    return result


def _worker_document(configuration: dict[str, object], case: str) -> dict[str, object]:
    public = base._WORK / configuration["qualification_id"] / case
    return {"schema_version": "ambit.controller-capture-fault-worker/v0.1", "case": case,
            "run_id": configuration["qualification_id"] + "-" + case, "execution_uid": configuration["execution_uid"],
            "execution_gid": configuration["execution_gid"], "socket": str(base._socket(configuration)),
            "runtime": configuration["runtime"], "runtime_sha256": configuration["runtime_sha256"],
            "public": str(public), "iterations": _ITERATIONS[case],
            **({'dns_port': configuration['network_dns_port']} if case in NETWORK_LOSS_CASES else {})}


def _launch_document(configuration: dict[str, object], case: str) -> dict[str, object]:
    result = base._launch_document(configuration, case, {})
    result["argv"][6] = _MODULE
    result["argv"][-1] = base._sha(_canonical(_worker_document(configuration, case)))
    return result


def _worker_wait(path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if path.exists():
            if base.trusted_file(path, mode=0o444) != b"release\n":
                raise ValueError("fault worker release bytes disagree")
            return
        time.sleep(0.01)
    raise TimeoutError("fault worker release timed out")


def _worker(configuration: dict[str, object]) -> int:
    case = configuration["case"]
    if (configuration["schema_version"] != "ambit.controller-capture-fault-worker/v0.1" or case not in CASES
            or configuration["iterations"] != _ITERATIONS[case] or os.geteuid() != configuration["execution_uid"]
            or os.getegid() != configuration["execution_gid"] or os.environ.get("AMBIT_RUN_ID") != configuration["run_id"]
            or os.environ.get("AMBIT_CONTROLLER_CAPTURE_SOCKET") != configuration["socket"]):
        raise ValueError("fault worker configuration or identity disagrees")
    public = Path(configuration["public"])
    def ready() -> None:
        if case == "receiver-interruption":
            read_fd, write_fd = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(read_fd)
                os.setsid()
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                os.write(write_fd, b"ready")
                os.close(write_fd)
                while True:
                    signal.pause()
            os.close(write_fd)
            try:
                if os.read(read_fd, 5) != b"ready":
                    raise ValueError("escaped descendant readiness failed")
            finally:
                os.close(read_fd)
        with (public / "data/ready").open("xb") as stream:
            stream.write(b"ready\n")
        _worker_wait(public / "release")
    def stress() -> None:
        if case == "process-loss":
            for _ in range(_ITERATIONS[case]):
                pid = os.fork()
                if pid == 0:
                    os._exit(0)
                if os.waitpid(pid, 0)[1] != 0:
                    raise ValueError("fault stress child failed")
        elif case == "filesystem-loss":
            for _ in range(_ITERATIONS[case]):
                descriptor = os.open(public / "stress-input", os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
                os.close(descriptor)
        elif case in NETWORK_LOSS_CASES:
            stress_network(case, _ITERATIONS[case], configuration['dns_port'])
        else:
            raise ValueError("interruption worker was unexpectedly released")
    def drain() -> None:
        with (public / "data/work-done").open("xb") as stream:
            stream.write(b"done\n")
        _worker_wait(public / "finish")
    if case == credential_fault.CASE:
        credential_fault.worker(configuration, ready)
        raise ValueError('credential fault worker unexpectedly returned')
    result = workload(case, ControllerCaptureClient(run_id=configuration["run_id"], socket_path=Path(configuration["socket"])), ready, stress, drain)
    os.write(1, _canonical(result))
    return 0


def assess_loss(channel: str, returncode: int, process: dict[str, object], files: dict[str, object]) -> dict[str, object]:
    if channel not in {"process", "filesystem"} or type(returncode) is not int or returncode != 0:
        raise ValueError("loss cell task did not succeed")
    target = process if channel == "process" else files
    lost = target["lost_record_count"]
    if type(lost) is not int or lost < 1:
        raise ValueError("loss qualification requires a positive observed loss count")
    if target[channel + "_channel_clean"] is not False:
        raise ValueError("lost channel was incorrectly declared clean")
    return {"channel": channel, "task_returncode": returncode, "target_lost_record_count": lost,
            "process_channel_clean": process["process_channel_clean"], "filesystem_channel_clean": files["filesystem_channel_clean"],
            "event_channels_clean": False, "full_workflow_qualified": False}


def verify_loss_sources(store: ControllerCaptureStore, output: Path, manifest_sha256: str, channel: str) -> dict[str, object]:
    report = json.loads(store._read(output / "launch-result.json"))
    runtime_context = report.get('schema_version') == 'ambit.controller-launch-result/v0.7'
    credentials = runtime_context or report.get("schema_version") == "ambit.controller-launch-result/v0.6"
    network = credentials or report.get('schema_version') == 'ambit.controller-launch-result/v0.5'
    executable = network or report.get("schema_version") == "ambit.controller-launch-result/v0.4"
    if {item.name for item in output.iterdir()} != {"launch-result.json", "stderr.raw", "stdout.raw", "process-capture", "filesystem-capture", "SHA256SUMS"} | ({"executable-capture", "task-exit.json"} if executable else set()) | ({'network-capture'} if network else set()) | ({"credential-capture"} if credentials else set()) | ({"runtime-context"} if runtime_context else set()):
        raise ValueError("fault launch inventory disagrees")
    before = _manifest(output, store.trusted_uid)
    marker = store._read(output / "SHA256SUMS")
    names = ("launch-result.json", "stderr.raw", "stdout.raw", *(("task-exit.json",) if executable else ()),
             "process-capture/SHA256SUMS", "filesystem-capture/SHA256SUMS", *(("executable-capture/SHA256SUMS",) if executable else ()), *(('network-capture/SHA256SUMS',) if network else ()), *(("credential-capture/SHA256SUMS",) if credentials else ()), *(("runtime-context/SHA256SUMS",) if runtime_context else ()))
    if base._sha(marker) != manifest_sha256 or marker != b"".join(f"{_file(output / name)}  {name}\n".encode() for name in names):
        raise ValueError("fault launch manifest disagrees")
    if report.get("schema_version") not in {"ambit.controller-launch-result/v0.3", "ambit.controller-launch-result/v0.4", 'ambit.controller-launch-result/v0.5', 'ambit.controller-launch-result/v0.6', 'ambit.controller-launch-result/v0.7'} or report.get("full_workflow_qualified") is not False:
        raise ValueError("fault launch schema or scope disagrees")
    if credentials:
        receipt = verify_controller_credential_lifecycle(store=store,
            launch_plan=output / "credential-capture/launch-plan.json", launch_plan_sha256=report["launch_plan_sha256"],
            expected_manifest_sha256=report["credential_capture"]["manifest_sha256"])
        if receipt != report["credential_capture"] or receipt["annotation_count"] != 0:
            raise ValueError("fault credential replay or expected empty snapshot disagrees")
    process = verify_controller_process_capture(store=store, directory=output / "process-capture", expected_manifest_sha256=report["process_capture"]["manifest_sha256"])
    if runtime_context:
        from .controller_runtime_context import verify_launch_runtime_context
        verify_launch_runtime_context(store=store, launch_output=output, launch_result=report,
            controller_finished_boottime_ns=process['controller_finished_boottime_ns'])
    files = verify_controller_filesystem_capture(store=store, directory=output / "filesystem-capture", expected_manifest_sha256=report["filesystem_capture"]["manifest_sha256"])
    if report["process_capture"] != process or report["filesystem_capture"] != files or report["event_channels_clean"] is not False:
        raise ValueError("fault channel receipt or combined quality disagrees")
    binding = json.loads(store._read(output / "process-capture/binding.json"))
    if report["run_id"] != process["run_id"] or report["pid"] != binding["controller_pid"]:
        raise ValueError("fault launch controller identity disagrees")
    network_role = NETWORK_LOSS_CASES.get(channel + '-loss')
    if network_role is not None and not network:
        raise ValueError('network fault requires native network capture')
    result = ({} if network_role is not None else assess_loss(channel, report["process_returncode"], process, files))
    if executable:
        identities = verify_controller_executable_capture(store=store, directory=output / "executable-capture",
            expected_manifest_sha256=report["executable_capture"]["manifest_sha256"])
        if identities != report["executable_capture"]:
            raise ValueError("fault executable capture receipt disagrees")
        if channel == "process" and (identities["identity_binding_status"] != "unresolved-incomplete-process-evidence" or identities["resolved_executable_count"] != 0):
            raise ValueError("process loss incorrectly yielded resolved executable identities")
        task_exit = {"schema_version": "ambit.controller-observed-task-exit/v0.1", "pid": report["pid"],
                     "run_id": binding["run_id"], "source_host": binding["source_host"], "boot_id": binding["boot_id"],
                     "clock_domain_id": "linux-boottime:" + binding["boot_id"], "controller_process_identity": binding["controller_process_identity"],
                     "process_returncode": report["process_returncode"], "controller_finished_boottime_ns": process["controller_finished_boottime_ns"],
                     "target_cgroup_id": binding["target_cgroup_id"]}
        if store._read(output / "task-exit.json") != _canonical(task_exit):
            raise ValueError("fault observed task exit disagrees")
        result.update(executable_channel_clean=identities["executable_channel_clean"], identity_binding_status=identities["identity_binding_status"])
    if network:
        network_receipt = verify_controller_network_capture(store=store, directory=output / 'network-capture',
            expected_manifest_sha256=report['network_capture']['manifest_sha256'])
        if network_receipt != report['network_capture']:
            raise ValueError('fault network capture receipt disagrees')
        result.update(network_channel_clean=network_receipt['network_channel_clean'], network_loss_qualified=False)
        if network_role is not None:
            terminal = json.loads(store._read(output / 'network-capture/native' / network_role / 'terminal.json'))
            result.update(assess_network_loss(network_role, report['process_returncode'], network_receipt, terminal))
    if before != _manifest(output, store.trusted_uid):
        raise ValueError("fault sources changed during replay")
    return result


def _context(root: Path, channel: str, *, live: bool = False) -> tuple[object, bytes]:
    if channel + '-loss' in NETWORK_LOSS_CASES:
        # Caller supplies the exact native producer directory, not a PID selector.
        payload = base.trusted_file(root / 'context.jsonl', mode=0o400)
        context = decode_network_sensor_record(payload)
        if not isinstance(context, NetworkSensorContext):
            raise ValueError('network fault collector context is invalid')
        return context, payload
    if live:
        candidates = tuple(root.glob(".native.*.partial"))
        if len(candidates) != 1:
            raise ValueError("fault collector has no unique owned native prefix")
        root = candidates[0]
    else:
        root = root / "native"
    path = root / ("process.jsonl.partial" if live and channel == "process" else "process.jsonl" if channel == "process" else "context.jsonl")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid() or metadata.st_nlink != 1 or metadata.st_mode & 0o022:
            raise ValueError("fault collector context source is unsafe")
        payload = stream.readline(1024 * 1024)
    context = decode_process_sensor_record_line(payload) if channel == "process" else decode_filesystem_sensor_record(payload)
    if not isinstance(context, ProcessSensorContext if channel == "process" else FilesystemSensorContext):
        raise ValueError("fault collector context is invalid")
    return context, payload


def _target(configuration: dict, store: ControllerCaptureStore, directory: Path, channel: str, *, live: bool = False) -> tuple:
    role = NETWORK_LOSS_CASES.get(channel + '-loss')
    if role is not None:
        context, payload = _context(directory / 'launch/network-capture/native' / role, channel, live=live)
        profile = json.loads(store._read(Path(configuration['network_profile'])))['producers'][role]
    else:
        context, payload = _context(directory / 'launch' / (channel + '-capture'), channel, live=live)
        profile = json.loads(store._read(Path(configuration[channel + '_profile'])))
    return context, payload, profile


def _pause(configuration: dict[str, object], store: ControllerCaptureStore, directory: Path, receiver: subprocess.Popen,
           case: str, public: Path, run_id: str) -> None:
    channel = case.split("-")[0]
    context, payload, profile = _target(configuration, store, directory, channel, live=True)
    process = PinnedProcess.open(context.collector_pid)
    resumed = False
    try:
        validate_collector(process.subject, collector_pid=context.collector_pid, collector_sha256=profile["collector_sha256"],
                           receiver_pid=receiver.pid, boot_id=context.boot_id, source_host=context.node_name)
        process.send(signal.SIGSTOP)
        stopped = process.stopped()
        stopped_at = clock()
        released_at = clock()
        base._public_write(store, public / "release", b"release\n")
        base._wait(configuration, run_id, lambda value: (public / "data/work-done").exists(), timeout=60)
        done_at, resume_at = clock(), clock()
        process.send(signal.SIGCONT)
        resumed = True
        after = observe_controller_process(pid=context.collector_pid)
        proof = {"schema_version": "ambit.controller-collector-pause/v0.1", "collector": process.subject.document(),
                 "stopped_collector": stopped.document(), "resumed_collector": after.document(), "receiver_pid": receiver.pid,
                 "stopped_boottime_ns": stopped_at, "release_boottime_ns": released_at,
                 "work_done_boottime_ns": done_at, "resume_requested_boottime_ns": resume_at, "pidfd_signalling": True}
        verify_pause_evidence(proof, collector_pid=context.collector_pid, collector_sha256=profile["collector_sha256"],
                              boot_id=context.boot_id, source_host=context.node_name)
        store._write(directory / "pause.json", _canonical(proof))
        store._write(directory / "collector-context.jsonl", payload)
    finally:
        try:
            if not resumed and not process.exited():
                process.send(signal.SIGCONT)
        finally:
            process.close()
    base._public_write(store, public / "finish", b"release\n")


def _interrupt(store: ControllerCaptureStore, directory: Path, cgroup: Path, receiver: subprocess.Popen, run_id: str) -> None:
    state, records = store._load(run_id)
    if len(records) != 1:
        raise ValueError("interruption worker is not held at its first proposal")
    pids = [int(value) for value in (cgroup / "cgroup.procs").read_text().split()]
    handles = []
    try:
        for pid in pids:
            handles.append(PinnedProcess.open(pid))
        subjects = [item.subject for item in handles]
        escaped = [item for item in subjects if item.pid != state.subject.pid]
        if (len(subjects) != 2 or not any(item.identity_key == state.subject.identity_key for item in subjects)
                or len(escaped) != 1 or int(stat_fields(escaped[0])[3]) != escaped[0].pid or int(stat_fields(escaped[0])[1]) != state.subject.pid
                or any(item.cgroup_id != cgroup.stat().st_ino or item.uid != state.subject.uid or item.boot_id != state.subject.boot_id
                       or item.executable_sha256 != state.subject.executable_sha256 for item in subjects)):
            raise ValueError("interruption descendants lack exact scope/lifetime evidence")
        for channel in ("process", "filesystem"):
            _ctx, payload = _context(directory / "launch" / (channel + "-capture"), channel, live=True)
            store._write(directory / (channel + "-context.jsonl"), payload)
        started = clock()
        base._stop_receiver(receiver)
        finished = clock()
        exited = [item.exited() for item in handles]
        if not all(exited) or _controller_scope_populated(cgroup):
            raise ValueError("receiver interruption left a live owned descendant")
        proof = {"schema_version": "ambit.controller-receiver-interruption/v0.1", "run_id": run_id,
                 "receiver_pid": receiver.pid, "receiver_returncode": receiver.returncode, "subjects": [item.document() for item in subjects],
                 "target_cgroup_id": cgroup.stat().st_ino, "descendant_exit_observed_by_pidfd": exited,
                 "cgroup_populated_after": False, "signal_requested_boottime_ns": started, "receiver_exited_boottime_ns": finished}
        store._write(directory / "interruption.json", _canonical(proof))
    finally:
        for handle in handles:
            handle.close()


def _failure_native(store: ControllerCaptureStore, root: Path, run_id: str, channel: str) -> None:
    native = root / "native"
    failure = json.loads(store._read(native / "runtime-failure.json"))
    manifest = json.loads(store._read(native / "runtime-failure-manifest.json"))
    expected_prefix = "ambit." + channel + "-channel-runtime-failure" if channel != "executable" else "ambit.trusted-executable-authority-failure"
    if (failure.get("schema_version") != expected_prefix + "/v0.1" or failure.get("run_id") != run_id
            or failure.get("failure_code") != "runtime-aborted"
            or manifest.get("schema_version") != expected_prefix + "-manifest/v0.1" or manifest.get("run_id") != run_id):
        raise ValueError("interruption did not retain the expected native abort")
    names = {item.name for item in native.iterdir()} - {"runtime-failure-manifest.json"}
    bindings = manifest.get("files")
    if not isinstance(bindings, list) or len(bindings) != len(names) or {item["name"] for item in bindings} != names:
        raise ValueError("interruption failure inventory disagrees")
    for item in bindings:
        path = native / item["name"]
        if (path.parent != native or item["name"] in {".", ".."} or set(item) != {"name", "sha256", "size_bytes"}
                or _file(path) != item["sha256"] or path.lstat().st_size != item["size_bytes"]):
            raise ValueError("interruption failure file binding disagrees")
    if any((root / name).exists() for name in ("SHA256SUMS", "summary.json")):
        raise ValueError("interrupted channel incorrectly published successful evidence")


def _verify_interruption(store: ControllerCaptureStore, directory: Path, run_id: str, cgroup: Path) -> dict[str, object]:
    state, records = store._load(run_id)
    proof = json.loads(store._read(directory / "interruption.json"))
    fields = {"schema_version", "run_id", "receiver_pid", "receiver_returncode", "subjects", "target_cgroup_id",
              "descendant_exit_observed_by_pidfd", "cgroup_populated_after", "signal_requested_boottime_ns", "receiver_exited_boottime_ns"}
    if (set(proof) != fields or proof["schema_version"] != "ambit.controller-receiver-interruption/v0.1" or proof["run_id"] != run_id
            or type(proof["receiver_returncode"]) is not int or proof["receiver_returncode"] != 0
            or type(proof["receiver_pid"]) is not int or proof["receiver_pid"] < 1
            or len(records) != 1 or records[0]["request"]["kind"] != "begin-tool"
            or not isinstance(proof["descendant_exit_observed_by_pidfd"], list)
            or len(proof["descendant_exit_observed_by_pidfd"]) != 2
            or any(item is not True for item in proof["descendant_exit_observed_by_pidfd"]) or proof["cgroup_populated_after"] is not False
            or any(type(proof[key]) is not int for key in ("signal_requested_boottime_ns", "receiver_exited_boottime_ns"))
            or not records[-1]["observed_monotonic_ns"] <= proof["signal_requested_boottime_ns"] <= proof["receiver_exited_boottime_ns"]
            or proof["target_cgroup_id"] != state.subject.cgroup_id or cgroup.stat().st_ino != state.subject.cgroup_id
            or _controller_scope_populated(cgroup)):
        raise ValueError("interruption cleanup or identity evidence disagrees")
    subjects = [_subject(item) for item in proof["subjects"]]
    escaped = [item for item in subjects if item.pid != state.subject.pid]
    if (len(subjects) != 2 or len(escaped) != 1 or int(stat_fields(escaped[0])[3]) != escaped[0].pid
            or int(stat_fields(escaped[0])[1]) != state.subject.pid or not any(item.identity_key == state.subject.identity_key for item in subjects)
            or any(item.cgroup_id != state.subject.cgroup_id or item.boot_id != state.subject.boot_id or item.uid != state.subject.uid
                   or item.executable_sha256 != state.subject.executable_sha256 for item in subjects)):
        raise ValueError("interruption descendant source identity disagrees")
    output = directory / "launch"
    if any((path / name).exists() for path, names in ((output, ("SHA256SUMS", "launch-result.json")),
            (store._root(run_id), ("SHA256SUMS", "summary.json"))) for name in names):
        raise ValueError("interrupted launch was incorrectly sealed")
    for channel in ("process", "filesystem"):
        root = output / (channel + "-capture")
        _failure_native(store, root, run_id, channel)
        context, payload = _context(root, channel)
        if (payload != store._read(directory / (channel + "-context.jsonl")) or context.node_name != state.subject.source_host
                or context.boot_id != state.subject.boot_id or context.target_cgroup_id != state.subject.cgroup_id):
            raise ValueError("interrupted native context changed or disagrees")
    launch_source, _launch_sha = _launch_source(store, output / "process-capture")
    if launch_source["schema_version"] in {"ambit.controller-launch-plan/v0.4", 'ambit.controller-launch-plan/v0.5', 'ambit.controller-launch-plan/v0.6'}:
        _failure_native(store, output / "executable-capture", run_id, "executable")
    if launch_source['schema_version'] in {'ambit.controller-launch-plan/v0.5', 'ambit.controller-launch-plan/v0.6'}:
        root = output / 'network-capture'
        if any((root / name).exists() for name in ('SHA256SUMS', 'summary.json', 'native/SHA256SUMS')):
            raise ValueError('interrupted network capture incorrectly sealed')
        failure = json.loads(store._read(root / 'native/failure.json'))
        config = decode_dynamic_network_configuration(store._read(root / 'native/configuration.json'))
        network_profile = json.loads(store._read(root / 'profile.json'))
        if (base._sha(store._read(root / 'profile.json')) != launch_source['network_capture_profile_sha256']
                or store._read(root / 'profile.json') != store._read(Path(launch_source['network_capture_profile']))):
            raise ValueError('interrupted network profile disagrees')
        expected = base.network_configuration(network_profile, run_id=run_id,
            cluster=store.registry.load(run_id).cluster_name, launch_sha=_launch_sha,
            cgroup=Path(launch_source['cgroup_directory']), cgroup_id=state.subject.cgroup_id)
        if config != expected:
            raise ValueError('interrupted network runtime controls disagree')
        if {p.name for p in (root / 'native').iterdir()} != {'configuration.json', 'failure.json', *ROLES}:
            raise ValueError('interrupted network inventory disagrees')
        if failure != {'run_id': run_id, 'reason': 'controller launch interrupted before network evidence finalization'}:
            raise ValueError('interrupted network abort evidence disagrees')
        if config['run_id'] != run_id or config['target_cgroup_id'] != state.subject.cgroup_id or config['launch_plan_sha256'] != _launch_sha:
            raise ValueError('interrupted network configuration disagrees')
        for role in ROLES:
            if {p.name for p in (root / 'native' / role).iterdir()} != {'context.jsonl', 'events.raw', 'terminal.json', 'collector.stderr'}:
                raise ValueError('interrupted network producer prefix is incomplete')
            context = decode_network_sensor_record(store._read(root / 'native' / role / 'context.jsonl'))
            if (context.node_name != state.subject.source_host or context.boot_id != state.subject.boot_id
                    or context.target_cgroup_id != state.subject.cgroup_id
                    or context.sensor_binary_sha256 != config['producers'][role]['collector_sha256']):
                raise ValueError('interrupted network context disagrees')
    native_process = _file(output / "process-capture/native/process.jsonl", read=True)
    births = [item for item in decode_process_sensor_stream(native_process) if isinstance(item, ProcessLifecycleEvent)
              and item.event_kind is ProcessEventKind.FORK and item.event.parent_pid == state.subject.pid
              and item.event.child_pid == escaped[0].pid and item.common.pid == state.subject.pid
              and item.common.cgroup_id == state.subject.cgroup_id and item.common.uid == state.subject.uid
              and records[0]["observed_monotonic_ns"] <= item.common.boot_ns <= proof["signal_requested_boottime_ns"]]
    if len(births) != 1:
        raise ValueError("interrupted descendant lacks exact kernel fork corroboration")
    return {"case": "receiver-interruption", "run_id": run_id, "owned_processes_exited": 2,
            "escaped_session_descendants_exited": 1, "cgroup_populated_after": False,
            "successful_launch_published": False, "successful_channels_published": False,
            "raw_failure_prefixes_retained": True, "scientific_measurement": False, "full_workflow_qualified": False}


def _prepare_cell(configuration: dict[str, object], store: ControllerCaptureStore, root: Path, work: Path, cgroups: Path,
                  case: str) -> tuple[Path, Path, Path, str]:
    directory, public, cgroup = root / "cells" / case, work / case, cgroups / case
    directory.mkdir(mode=0o700)
    public.mkdir(mode=0o755)
    public.chmod(0o755)
    data = public / "data"
    data.mkdir(mode=0o700)
    os.chown(data, configuration["execution_uid"], configuration["execution_gid"])
    data.chmod(0o700)
    cgroup.mkdir(mode=0o755)
    cgroup.chmod(0o755)
    base._public_write(store, public / "stress-input", PROBE_BYTES)
    store._write(directory / "stress-input.json", _canonical({**_identity(public / "stress-input"), "sha256": base._sha(PROBE_BYTES)}))
    worker_config = _worker_document(configuration, case)
    base._public_write(store, public / "worker.json", _canonical(worker_config))
    contract = _canonical(fault_contract(case))
    store._write(directory / "contract.json", contract)
    now = datetime.now(timezone.utc)
    plan = ProductionNativeRunPlan(run_id=worker_config["run_id"], cluster_name=configuration["cluster_name"],
        execution_uid=configuration["execution_uid"], task_id=fault_contract(case)["task_id"], task_contract_sha256=base._sha(contract),
        created_at_utc=now, expires_at_utc=now + timedelta(minutes=15), attempts=(ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),))
    store.registry.register(plan)
    store._write(directory / "run-plan.json", encode_production_native_run_plan(plan))
    profile = _canonical(_launch_document(configuration, case))
    store._write(base._launch_root(configuration) / (plan.run_id + ".json"), profile)
    return directory, public, cgroup, plan.run_id


def _replay(configuration: dict[str, object], root: Path, store: ControllerCaptureStore) -> dict[str, object]:
    base._check_sources(configuration, root / "input-binaries")
    if {item.name for item in (root / "cells").iterdir()} != set(CASES):
        raise ValueError("fault qualification case coverage disagrees")
    if {item.name for item in (root / "input-binaries").iterdir()} != {"python", "child", "runuser", "credential-classification.json"}:
        raise ValueError("fault qualification helper inventory disagrees")
    if store._read(root / "input-binaries/credential-classification.json") != base._credential_policy():
        raise ValueError("fault qualification credential classification disagrees")
    if {item.name for item in store.root.iterdir()} != {configuration["qualification_id"] + "-" + case for case in CASES}:
        raise ValueError("fault qualification capture inventory disagrees")
    for name in ("receiver.stdout", "receiver.stderr"):
        store._read(root / name)
    if {item.name for item in base._launch_root(configuration).iterdir()} != {configuration["qualification_id"] + "-" + case + ".json" for case in CASES}:
        raise ValueError("fault launch profile inventory disagrees")
    results, host_boot = [], set()
    for case in CASES:
        directory, public = root / "cells" / case, base._WORK / configuration["qualification_id"] / case
        run_id = configuration["qualification_id"] + "-" + case
        shared = {"contract.json", "run-plan.json", "stress-input.json", "launch", "assessment.json"}
        specific = ({"interruption.json", "process-context.jsonl", "filesystem-context.jsonl"} if case == "receiver-interruption"
                    else {"credential-injection.json", "credential-containment.json"} if case == credential_fault.CASE
                    else {"collector-exit.json"} if case in EXIT_CASES
                    else {"source.json", "pause.json", "collector-context.jsonl"})
        if {item.name for item in directory.iterdir()} != shared | specific:
            raise ValueError("fault cell source inventory disagrees")
        plan = store.registry.load(run_id)
        if (store._read(directory / "contract.json") != _canonical(fault_contract(case))
                or plan.task_contract_sha256 != base._sha(_canonical(fault_contract(case))) or plan.task_id != fault_contract(case)["task_id"]
                or plan.execution_uid != configuration["execution_uid"] or plan.cluster_name != configuration["cluster_name"]
                or plan.attempts != (ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),)
                or store._read(directory / "run-plan.json") != encode_production_native_run_plan(plan)
                or base.trusted_file(public / "worker.json", mode=0o444) != _canonical(_worker_document(configuration, case))
                or store._read(base._launch_root(configuration) / (run_id + ".json")) != _canonical(_launch_document(configuration, case))):
            raise ValueError("fault frozen plan, worker or launch disagrees")
        identity = {**_identity(public / "stress-input"), "sha256": _file(public / "stress-input")}
        if identity["sha256"] != base._sha(PROBE_BYTES) or store._read(directory / "stress-input.json") != _canonical(identity):
            raise ValueError("fault stress input object changed")
        if case == "receiver-interruption":
            result = _verify_interruption(store, directory, run_id, base._CGROUP / configuration["qualification_id"] / case)
        elif case == credential_fault.CASE:
            result = credential_fault.verify(store, directory, run_id)
            if base.trusted_file(public / 'release', mode=0o444) != b'release\n':
                raise ValueError('credential fault release control disagrees')
        elif case in EXIT_CASES:
            result = verify_exit(store, directory, run_id, EXIT_CASES[case])
        else:
            source = json.loads(store._read(directory / "source.json"))
            if set(source) != {"launch_manifest_sha256"}:
                raise ValueError("fault loss source fields disagree")
            result = {"case": case, "run_id": run_id, **verify_loss_sources(store, directory / "launch", source["launch_manifest_sha256"], case.split("-")[0])}
            report = json.loads(store._read(directory / "launch/launch-result.json"))
            capture = store.verify(run_id)
            if (report["controller_capture"] != capture or capture["record_count"] != 5
                    or store._read(directory / "launch/stdout.raw") != _canonical(expected_worker_result(case)) or store._read(directory / "launch/stderr.raw")):
                raise ValueError("fault worker or proposal capture disagrees")
            channel = case.split("-")[0]
            context, payload, profile = _target(configuration, store, directory, channel)
            if payload != store._read(directory / "collector-context.jsonl"):
                raise ValueError("fault paused collector context changed")
            pause = json.loads(store._read(directory / "pause.json"))
            verify_pause_evidence(pause, collector_pid=context.collector_pid,
                collector_sha256=profile["collector_sha256"], boot_id=context.boot_id, source_host=context.node_name)
            state, records = store._load(run_id)
            if (report["launch_plan_sha256"] != base._sha(_canonical(_launch_document(configuration, case)))
                    or report["run_id"] != run_id or not state.enrollment["observed_monotonic_ns"] <= pause["stopped_boottime_ns"]
                    <= pause["release_boottime_ns"] <= records[1]["observed_monotonic_ns"] <= records[2]["observed_monotonic_ns"]
                    <= pause["work_done_boottime_ns"] <= pause["resume_requested_boottime_ns"] <= records[3]["observed_monotonic_ns"]):
                raise ValueError("fault collector pause and execute-phase ordering disagree")
            for name in ("release", "finish"):
                if base.trusted_file(public / name, mode=0o444) != b"release\n":
                    raise ValueError("fault release controls disagree")
        if store._read(directory / "assessment.json") != _canonical(result):
            raise ValueError("fault assessment semantic replay disagrees")
        state, _records = store._load(run_id)
        _verify_requests(case, _records)
        if case == "receiver-interruption" or case in EXIT_CASES:
            prefix = verify_controller_credential_prefix(store=store,
                launch_plan=base._launch_root(configuration) / (run_id + ".json"),
                launch_plan_sha256=base._sha(_canonical(_launch_document(configuration, case))))
            if prefix["annotation_count"] != 0 or prefix["snapshot_count"] != len(_records):
                raise ValueError("interrupted credential prefix disagrees")
        host_boot.add((state.subject.source_host, state.subject.boot_id))
        results.append(result)
    if len(host_boot) != 1:
        raise ValueError("fault qualification host or boot changed between cells")
    source_host, boot_id = next(iter(host_boot))
    return {"schema_version": _SCHEMA, "qualification_id": configuration["qualification_id"],
            "status": "paired-controller-loss-and-interruption-cells-passed", "cells": results,
            "source_host": source_host, "boot_id": boot_id,
            "producer_runtime_sha256": configuration["runtime_sha256"], "isolated_receiver": True,
            "scientific_measurement": False, "full_workflow_qualified": False, "slurm_submissions": 0,
            'network_loss_qualified': True, 'network_collector_exit_qualified': True,
            'credential_policy_failure_qualified': True, 'arbitrary_credential_reader_failures_qualified': False,
            "remaining_gates": ["other-controller-authority-channels", "scheduler-cross-source-qualification", "corroborated-state-and-evaluation", "complete-G"],
            "verification": "pass"}


def run(configuration: dict[str, object]) -> dict[str, object]:
    for required in ((os, "pidfd_open"), (signal, "pidfd_send_signal")):
        if not callable(getattr(required[0], required[1], None)):
            raise ValueError("fault qualification requires Linux pidfd signalling")
    configuration = base._validate_configuration(configuration)
    store, root, work, cgroups = base._prepare_boundary(configuration, CASES)
    receiver, active = None, None
    try:
        receiver = base._start_receiver(configuration, root)
        for case in CASES:
            directory, public, cgroup, run_id = _prepare_cell(configuration, store, root, work, cgroups, case)
            active = (cgroup, cgroup.stat().st_ino)
            base._client(configuration, "src.ambit.controller_launch_cli", ["start", run_id, "--socket", str(base._socket(configuration))])
            base._wait(configuration, run_id, lambda value: (public / "data/ready").exists(), timeout=60)
            if case == "receiver-interruption":
                _interrupt(store, directory, cgroup, receiver, run_id)
                receiver = None
                result = _verify_interruption(store, directory, run_id, cgroup)
            elif case == credential_fault.CASE:
                credential_fault.inject(configuration, store, directory, public, receiver, run_id)
                result = credential_fault.verify(store, directory, run_id)
            elif case in EXIT_CASES:
                inject_exit(configuration, store, directory, receiver, run_id, EXIT_CASES[case])
                result = verify_exit(store, directory, run_id, EXIT_CASES[case])
            else:
                _pause(configuration, store, directory, receiver, case, public, run_id)
                completed = base._wait(configuration, run_id, lambda value: value["disposition"] == "completed")
                source = {"launch_manifest_sha256": completed["result"]["manifest_sha256"]}
                store._write(directory / "source.json", _canonical(source))
                result = {"case": case, "run_id": run_id, **verify_loss_sources(store, directory / "launch", source["launch_manifest_sha256"], case.split("-")[0])}
            store._write(directory / "assessment.json", _canonical(result))
            active = None
        for name in ("receiver.stdout", "receiver.stderr"):
            (root / name).chmod(0o400)
        report = _replay(configuration, root, store)
        store._write(root / "qualification.json", _canonical(report))
        marker = _manifest(root, 0)
        store._write(root / "SHA256SUMS", marker)
        store._sync_directories(root, root.parent)
        return {**report, "manifest_sha256": base._sha(marker), "package": str(root)}
    except BaseException as exc:
        failure = {"schema_version": "ambit.controller-capture-fault-failure/v0.1", "detail": str(exc), "exception_type": type(exc).__name__}
        try:
            if active is not None and _controller_scope_populated(active[0]):
                _terminate_controller_scope(*active)
        except (OSError, ValueError) as cleanup:
            failure["scope_cleanup_failure"] = str(cleanup)
        if receiver is not None:
            try:
                base._stop_receiver(receiver)
            except (OSError, ValueError, subprocess.SubprocessError) as cleanup:
                failure["receiver_cleanup_failure"] = str(cleanup)
        store._write(root / "failure.json", _canonical(failure))
        raise


def verify(configuration: dict[str, object], manifest_sha256: str) -> dict[str, object]:
    configuration = base._validate_configuration(configuration)
    root = base._OUTPUT / configuration["qualification_id"]
    if {item.name for item in root.iterdir()} != {"configuration.json", "input-binaries", "capture", "launch-plans", "cells", "receiver.stdout", "receiver.stderr", "qualification.json", "SHA256SUMS"}:
        raise ValueError("fault qualification package inventory disagrees")
    store = ControllerCaptureStore(root=base._capture_root(configuration), registry=ProductionNativeRunRegistry(root=base._REGISTRY, read_only=True),
                                   runtime_sha256=configuration["runtime_sha256"])
    marker = store._read(root / "SHA256SUMS")
    if (base._sha(marker) != manifest_sha256 or marker != _manifest(root, 0)
            or store._read(root / "configuration.json") != _canonical(configuration)):
        raise ValueError("fault qualification manifest or configuration disagrees")
    report = _replay(configuration, root, store)
    if store._read(root / "qualification.json") != _canonical(report) or marker != _manifest(root, 0):
        raise ValueError("fault qualification semantic replay disagrees")
    return {**report, "manifest_sha256": manifest_sha256, "package": str(root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("run", "verify", "worker"):
        command = commands.add_parser(name)
        command.add_argument("--configuration", type=Path, required=True)
        command.add_argument("--configuration-sha256", required=True)
        if name == "verify": command.add_argument("--manifest-sha256", required=True)
    arguments = parser.parse_args(argv)
    try:
        payload = base.trusted_file(arguments.configuration, mode=0o444 if arguments.action == "worker" else 0o400)
        configuration = json.loads(payload)
        if base._sha(payload) != arguments.configuration_sha256 or _canonical(configuration) != payload:
            raise ValueError("fault configuration digest or encoding disagrees")
        require_pinned_runtime(Path(configuration["runtime"]), configuration["runtime_sha256"])
        if arguments.action == "worker": return _worker(configuration)
        if sys.platform != "linux" or os.geteuid() != 0:
            raise ValueError("fault qualification requires Linux root")
        result = run(configuration) if arguments.action == "run" else verify(configuration, arguments.manifest_sha256)
        require_pinned_runtime(Path(configuration["runtime"]), configuration["runtime_sha256"])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"ambit-controller-capture-fault-qualification: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 65
    print(_canonical(result).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
