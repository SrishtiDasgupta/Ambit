"""Bounded paired process/filesystem qualification through an isolated receiver.

No Slurm job is submitted. Native attempt fields are unused preregistered ceilings,
not observed allocations. This engineering qualifier cannot publish scientific G.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import pwd
import re
import signal
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_launcher_linux import _probe_receiver, _controller_scope_populated, _terminate_controller_scope
from .controller_capture_qualification_worker import CASES, expected_result, phase_requests, worker, peer_probe
from .controller_process_capture import _manifest, _artifacts, decode_controller_process_profile, verify_controller_process_capture
from .controller_filesystem_capture import decode_controller_filesystem_profile, verify_controller_filesystem_capture
from .controller_executable_capture import decode_controller_executable_profile, verify_controller_executable_capture, _check_artifacts as _executable_artifacts
from .controller_qualification_filesystem_probes import create_filesystem_probes, freeze_filesystem_probes, verify_filesystem_probes
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .host_process_projection import derive_host_process_projection
from .pilot_task_ancestry_normalizer import VerifiedProcessAnchor
from .production_native_run_evidence import _file
from .trusted_capture_inputs import trusted_file, trusted_metadata as _trusted_metadata
from .trusted_control_publication import publish_trusted_control
from .controller_network_capture import verify_controller_network_capture, _configuration as network_configuration
from .controller_credential_lifecycle import verify_controller_credential_lifecycle
from .controller_coverage import inspect_controller_coverage
from .network_dynamic_runtime import _artifacts as network_artifacts, ROLES
from .network_channel_dynamic_capture import DynamicNetworkComponent, build_dynamic_network_capture
from .network_channel_capture import NetworkChannelComponentRole
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .controller_qualification_network_probes import probe_plan, assess_network_probes
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import (
    ProductionNativeRunAttempt, ProductionNativeRunPlan, ProductionNativeRunRegistry,
    decode_production_native_run_plan, encode_production_native_run_plan,
)
from .schemas.process_sensor_records import ProcessEventKind, ProcessLifecycleEvent
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .controller_qualification_exec_arguments import child_argument_vectors, assess_arguments


_SCHEMA = "ambit.controller-capture-qualification/v0.7"
_CONFIG = "ambit.controller-capture-qualification-configuration/v0.5"
_INPUT_FIELDS = {"schema_version", "qualification_id", "runtime", "runtime_sha256", "producer_runtime",
                 "producer_runtime_sha256", "python_sha256", "process_profile", "process_profile_sha256",
                 "deployment", "deployment_sha256", "execution_uid", "execution_gid", "cluster_name",
                 "child_executable_sha256", "runuser_sha256", "filesystem_profile", "filesystem_profile_sha256", "executable_profile", "executable_profile_sha256",
                 "network_profile", "network_profile_sha256", "network_dns_port"}
_REGISTRY = Path("/var/lib/ambit/native-run-registry")
_OUTPUT = Path("/var/lib/ambit/qualification-evidence")
_WORK = Path("/var/lib/ambit-controller-qualification-work")
_CGROUP = Path("/sys/fs/cgroup/ambit-controller-qualification")
_SOCKET_ROOT = Path("/run/ambit/controller-qualification")
_CHILD = Path("/usr/bin/true")
_PYTHON = Path("/usr/bin/python3.10")
_RUNUSER = Path("/usr/sbin/runuser")
_BOOTSTRAP = "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module(sys.argv.pop(1),run_name='__main__')"
_CHILDREN = 8


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def qualification_contract(case: str, child_count: int, *, filesystem_probe_sha256: str | None = None, executable: bool = False,
                           network_probe_sha256: str | None = None, arguments: bool = False, passive: bool = False) -> dict[str, object]:
    expected_result(case, child_count)
    result = {"schema_version": "ambit.controller-capture-engineering-contract/v0.1", "case": case,
            "task_id": "task:controller-capture-qualification:" + case, "child_count": child_count,
            "expected_returncode": 7 if case == "declared-failure" else 0,
            "scope": "controller-launch-process-and-peer-checks", "slurm_submissions": 0,
            "scientific_measurement": False}
    if filesystem_probe_sha256 is not None:
        if re.fullmatch(r"[0-9a-f]{64}", filesystem_probe_sha256) is None:
            raise ValueError("qualification filesystem probe digest is invalid")
        result.update(schema_version="ambit.controller-capture-engineering-contract/v0.2",
                      scope="controller-process-filesystem-and-peer-checks", filesystem_probe_sha256=filesystem_probe_sha256)
    if executable:
        result.update(schema_version="ambit.controller-capture-engineering-contract/v0.3", expected_successful_execs=child_count + 1,
                      scope="controller-process-filesystem-executable-and-peer-checks")
    if network_probe_sha256 is not None:
        if not executable or filesystem_probe_sha256 is None or re.fullmatch(r'[0-9a-f]{64}', network_probe_sha256) is None:
            raise ValueError('qualification network probe contract is invalid')
        result.update(schema_version='ambit.controller-capture-engineering-contract/v0.4',
                      scope='controller-process-filesystem-executable-network-and-peer-checks',
                      network_probe_sha256=network_probe_sha256)
    if arguments:
        if not executable or child_count != len(child_argument_vectors()):
            raise ValueError("argument probes require eight observed child executions")
        result.update(schema_version="ambit.controller-capture-engineering-contract/v0.5",
                      argument_probe_vectors=[list(vector) for vector in child_argument_vectors()])
    if type(passive) is not bool or (passive and (not arguments or network_probe_sha256 is None)):
        raise ValueError('passive qualification requires all declared native source controls')
    if passive:
        result.update(schema_version='ambit.controller-capture-engineering-contract/v0.6',
            scope='controller-passive-execution-and-other-declared-source-checks',
            permission_stream_required=False, content_identity_qualified=False)
    return result


def assess_passive_executables(receipt: dict, rows: list[dict], *, expected_count: int) -> dict:
    """Check known positive-control occurrences after independent native replay.

    Missing hashes remain uncertainty; they cannot satisfy the legacy content gate.
    This function alone cannot certify the provenance of caller-supplied receipts.
    """
    if (type(expected_count) is not int or expected_count < 1
            or receipt.get('schema_version') != 'ambit.controller-executable-capture/v0.2'
            or receipt.get('executable_channel_clean') is not True
            or receipt.get('permission_stream_required') is not False
            or receipt.get('content_identity') != 'not-established'
            or receipt.get('native_join_complete') is not True
            or any(type(receipt.get(k)) is not int or receipt[k] != expected_count for k in
                   ('native_execution_count', 'successful_exec_observation_count', 'matched_successful_exec_count',
                    'unresolved_executable_count', 'unresolved_successful_exec_content_count'))
            or any(type(receipt.get(k)) is not int or receipt[k] != 0 for k in
                   ('resolved_executable_count', 'unresolved_native_join_count', 'unmatched_successful_exec_count', 'unresolved_lineage_count'))
            or len(rows) != expected_count
            or any(row.get('workflow_attribution') != 'confirmed' or row.get('native_join_status') != 'unique-native-match'
                   or row.get('executable_sha256') is not None or row.get('observed_file_object') is None
                   or row.get('uncertain') is not True
                   or any(type(row.get(k)) is not int or row[k] < 1 for k in
                          ('source_sequence', 'successful_exec_sequence')) for row in rows)
            or any(len({row[k] for row in rows}) != expected_count for k in
                   ('source_sequence', 'successful_exec_sequence'))):
        raise ValueError('passive qualification occurrence inventory or uncertainty disagrees')
    return dict(executable_channel_clean=True, passive_exec_occurrences_qualified=True,
        observed_execution_count=expected_count, resolved_executable_count=0,
        unresolved_executable_count=expected_count, content_identity_qualified=False)


def _passive_profile(configuration: dict[str, object]) -> bool:
    payload = trusted_file(Path(configuration['executable_profile']), mode=0o400)
    if _sha(payload) != configuration['executable_profile_sha256']:
        raise ValueError('qualification passive profile pin disagrees')
    return decode_controller_executable_profile(payload)['schema_version'] == 'ambit.controller-executable-capture-profile/v0.3'


def require_complete_qualification_launch(receipt: dict) -> dict:
    """Do not mistake a completed program for a completely published capture."""
    report = receipt.get('launch_result') if isinstance(receipt, dict) else None
    report = report if isinstance(report, dict) else {}
    pin = receipt.get('manifest_sha256') if isinstance(receipt, dict) else None
    if (isinstance(receipt, dict) and receipt.get('schema_version') == 'ambit.controller-launch-receipt/v0.7'
            and report.get('schema_version') == 'ambit.controller-launch-result/v0.7'
            and report.get('observation_complete', True) is True
            and report.get('capture_publication_complete', True) is True
            and isinstance(pin, str) and re.fullmatch(r'[0-9a-f]{64}', pin)):
        return receipt
    failures = report.get('observation_failures', {})
    details = []
    if isinstance(failures, dict):
        for key in sorted(k for k in failures if isinstance(k, str))[:16]:
            value = failures[key]
            error = value.get('error_type') if isinstance(value, dict) else None
            if re.fullmatch(r'[A-Za-z0-9._/-]{1,80}', key) and isinstance(error, str) and re.fullmatch(r'[A-Za-z0-9_.]{1,80}', error):
                details.append(key + ':' + error)
    code = report.get('process_returncode')
    code = str(code) if type(code) is int else 'unknown'
    raise ValueError('qualification launch capture incomplete (program return code=' + code
                     + '; failed observations: ' + (', '.join(details) or 'see retained launch-diagnostic.json') + ')')


def verify_cell(*, store: ControllerCaptureStore, directory: Path, source: dict[str, object], filesystem: bool = False, executable: bool = False,
                network: bool = False) -> dict[str, object]:
    """Reconstruct a cell from its actual launch, kernel stream and enrollment."""
    if set(source) != {"case", "run_id", "child_count", "launch_output", "launch_manifest_sha256", "launch_profile", "launch_profile_sha256"}:
        raise ValueError("qualification cell source fields disagree")
    case, count = source["case"], source["child_count"]
    probe_payload = store._read(directory / "filesystem-probes.json") if filesystem else None
    network_payload = store._read(directory / 'network-probes.json') if network else None
    contract_schema = json.loads(store._read(directory / 'contract.json')).get('schema_version')
    passive = contract_schema == 'ambit.controller-capture-engineering-contract/v0.6'
    arguments = passive or contract_schema == 'ambit.controller-capture-engineering-contract/v0.5'
    contract_document = qualification_contract(case, count, filesystem_probe_sha256=None if probe_payload is None else _sha(probe_payload), executable=executable,
        network_probe_sha256=None if network_payload is None else _sha(network_payload), arguments=arguments, passive=passive)
    contract = _canonical(contract_document)
    if store._read(directory / "contract.json") != contract:
        raise ValueError("qualification contract disagrees")
    plan_bytes = store._read(directory / "run-plan.json")
    plan = decode_production_native_run_plan(plan_bytes)
    if (plan.run_id != source["run_id"] or plan.task_id != qualification_contract(case, count)["task_id"]
            or plan.task_contract_sha256 != _sha(contract) or encode_production_native_run_plan(store.registry.load(plan.run_id)) != plan_bytes):
        raise ValueError("qualification frozen run plan disagrees")
    output = Path(source["launch_output"])
    profile = store._read(Path(source["launch_profile"]))
    credentials = json.loads(profile).get("schema_version") == "ambit.controller-launch-plan/v0.6"
    store._directory(output)
    report_payload = store._read(output / "launch-result.json")
    report = json.loads(report_payload)
    runtime_context = report.get('schema_version') == 'ambit.controller-launch-result/v0.7'
    if runtime_context and not credentials:
        raise ValueError('runtime context requires the current credential launch plan')
    if {path.name for path in output.iterdir()} != ({"launch-result.json", "stdout.raw", "stderr.raw", "process-capture", "SHA256SUMS"} | ({"filesystem-capture"} if filesystem else set()) | ({"executable-capture", "task-exit.json"} if executable else set()) | ({'network-capture'} if network else set()) | ({"credential-capture"} if credentials else set()) | ({"runtime-context"} if runtime_context else set())):
        raise ValueError("qualification launch inventory disagrees")
    tree = _manifest(output, store.trusted_uid)
    marker = store._read(output / "SHA256SUMS")
    expected_marker = b"".join(f"{_file(output / name)}  {name}\n".encode()
        for name in ("launch-result.json", "stderr.raw", "stdout.raw", *(("task-exit.json",) if executable else ()), "process-capture/SHA256SUMS", *(("filesystem-capture/SHA256SUMS",) if filesystem else ()), *(("executable-capture/SHA256SUMS",) if executable else ()), *(('network-capture/SHA256SUMS',) if network else ()), *(("credential-capture/SHA256SUMS",) if credentials else ()), *(("runtime-context/SHA256SUMS",) if runtime_context else ())))
    if marker != expected_marker or _sha(marker) != source["launch_manifest_sha256"]:
        raise ValueError("qualification launch manifest disagrees")
    profile = store._read(Path(source["launch_profile"]))
    if _sha(profile) != source["launch_profile_sha256"] or json.loads(profile)["output_directory"] != str(output):
        raise ValueError("qualification launch configuration disagrees")
    report_payload = store._read(output / "launch-result.json")
    report = json.loads(report_payload)
    if (report.get("schema_version") != ('ambit.controller-launch-result/v0.7' if runtime_context else 'ambit.controller-launch-result/v0.6' if credentials else 'ambit.controller-launch-result/v0.5' if network else "ambit.controller-launch-result/v0.4" if executable else "ambit.controller-launch-result/v0.3" if filesystem else "ambit.controller-launch-result/v0.2") or report.get("run_id") != plan.run_id
            or report.get("launch_plan_sha256") != source["launch_profile_sha256"]
            or report.get("process_returncode") != qualification_contract(case, count)["expected_returncode"]
            or report.get("full_workflow_qualified") is not False or _canonical(report) != report_payload
            or store._read(output / "stdout.raw") != _canonical(expected_result(case, count)) or store._read(output / "stderr.raw")):
        raise ValueError("qualification launch result or worker oracle disagrees")
    if credentials:
        credential_receipt = verify_controller_credential_lifecycle(store=store, launch_plan=Path(source["launch_profile"]),
            launch_plan_sha256=source["launch_profile_sha256"], expected_manifest_sha256=report["credential_capture"]["manifest_sha256"])
        expected_annotations = credential_receipt["request_boundary_count"] if case == "table-summary" else 0
        if credential_receipt != report["credential_capture"] or credential_receipt["annotation_count"] != expected_annotations:
            raise ValueError("qualification credential presence or replay disagrees")
        for snapshot in (output / "credential-capture").glob("proposal-*/snapshot"):
            if any(b"synthetic-not-a-secret" in _file(path, read=True)
                   for path in snapshot.rglob("*") if path.is_file()):
                raise ValueError("qualification credential value was retained in snapshot evidence")
    capture = store.verify(plan.run_id)
    if capture != report["controller_capture"] or capture["record_count"] != 5 or capture["workflow_state"] != "proposals-only":
        raise ValueError("qualification proposal capture disagrees")
    journal = tuple(json.loads(line) for line in store._read(store._root(plan.run_id) / "phase-journal.jsonl").splitlines())
    for record, (stage, kind, payload) in zip(journal, phase_requests(case, count)):
        request = record["request"]
        if (request["stage"], request["kind"], request["payload_sha256"]) != (stage, kind, _sha(payload)):
            raise ValueError("qualification proposal request disagrees")
    process = verify_controller_process_capture(store=store, directory=output / "process-capture",
        expected_manifest_sha256=report["process_capture"]["manifest_sha256"])
    if runtime_context:
        from .controller_runtime_context import verify_launch_runtime_context
        verify_launch_runtime_context(store=store, launch_output=output, launch_result=report,
            controller_finished_boottime_ns=process['controller_finished_boottime_ns'])
    if process != report["process_capture"] or not process["process_channel_clean"]:
        raise ValueError("qualification process channel is not clean")
    binding = json.loads(store._read(output / "process-capture/binding.json"))
    if report["pid"] != binding["controller_pid"]:
        raise ValueError("qualification controller PID disagrees")
    payload = _file(output / "process-capture/channel/process.jsonl", read=True)
    projection = derive_host_process_projection(run_id=plan.run_id, contract_task_id=plan.task_id, process_payload=payload,
        anchor=VerifiedProcessAnchor(binding["controller_pid"], binding["controller_start_ticks"], binding["target_cgroup_id"], "trusted-controller-enrollment"),
        enrolled_boottime_ns=binding["enrolled_boottime_ns"], controller_finished_boottime_ns=process["controller_finished_boottime_ns"])
    events = [item for item in decode_process_sensor_stream(payload) if isinstance(item, ProcessLifecycleEvent)]
    children = {item.event.child_pid for item in events if item.event_kind is ProcessEventKind.FORK and item.common.tgid == binding["controller_pid"]}
    executions = {item.common.tgid for item in events if item.event_kind is ProcessEventKind.EXEC}
    exits = {item.common.pid for item in events if item.event_kind is ProcessEventKind.EXIT}
    attributed = {item.process_vertex_id for item in projection.attributions if item.contract_task_id == plan.task_id}
    child_vertices = {item.process_vertex_id for item in projection.projection.process_vertices if item.tgid in children}
    if (len(children) != count or not children <= executions or not children <= exits or not child_vertices <= attributed
            or binding["controller_pid"] not in exits or process["event_count"] != 3 * count + 2
            or len(projection.projection.task_vertices) != count + 1 or len(projection.projection.process_vertices) != count + 1
            or any(item.contract_task_id != plan.task_id for item in projection.attributions)
            or store.registry.load_bindings(plan.run_id)):
        raise ValueError("qualification child birth exec exit or attribution coverage disagrees")
    if tree != _manifest(output, store.trusted_uid):
        raise ValueError("qualification source changed during replay")
    result = {"case": case, "run_id": plan.run_id, "process_returncode": report["process_returncode"],
            "process_channel_clean": True, "event_count": process["event_count"], "observed_child_count": len(children),
            "lost_record_count": process["lost_record_count"], "source_host": process["source_host"], "boot_id": binding["boot_id"],
            "kernel_release": decode_process_sensor_stream(payload)[0].kernel_release, "clock_domain_id": process["clock_domain_id"],
            "workflow_state": "proposals-only", "full_workflow_qualified": False}
    if credentials:
        result.update(credential_snapshot_count=credential_receipt["request_boundary_count"],
                      credential_annotation_count=credential_receipt["annotation_count"])
    if filesystem:
        files = verify_controller_filesystem_capture(store=store, directory=output / "filesystem-capture",
            expected_manifest_sha256=report["filesystem_capture"]["manifest_sha256"])
        if (files != report["filesystem_capture"] or files["filesystem_channel_clean"] is not True
                or report.get("event_channels_clean") is not True or files["clock_domain_id"] != process["clock_domain_id"]
                or files["source_host"] != process["source_host"] or files["controller_finished_boottime_ns"] != process["controller_finished_boottime_ns"]):
            raise ValueError("paired qualification filesystem source is not clean or disagrees")
        raw = _file(output / "filesystem-capture/channel/filesystem.raw", read=True)
        records = tuple(decode_filesystem_open_record(raw[index:index + FILESYSTEM_SENSOR_RECORD_BYTES_V01])
                        for index in range(0, len(raw), FILESYSTEM_SENSOR_RECORD_BYTES_V01))
        interval = (journal[2]["observed_monotonic_ns"], journal[3]["observed_monotonic_ns"])
        root_rows = [item for item in projection.attributions if item.process_vertex_id == binding["controller_process_identity"]
                     and item.contract_task_id == plan.task_id]
        if (len(root_rows) != 1 or root_rows[0].active_from_boottime_ns is None or root_rows[0].active_until_boottime_ns is None
                or not root_rows[0].active_from_boottime_ns <= interval[0] <= interval[1] <= root_rows[0].active_until_boottime_ns):
            raise ValueError("filesystem probes lack exact process-lifetime attribution")
        probes = verify_filesystem_probes(json.loads(probe_payload), records, binding=binding,
                                         execution_gid=json.loads(profile)["gid"], interval=interval)
        result.update(filesystem_channel_clean=True, filesystem_event_count=files["event_count"],
                      filesystem_lost_record_count=files["lost_record_count"], filesystem_probe_counts=probes)
        if tree != _manifest(output, store.trusted_uid):
            raise ValueError("paired qualification sources changed during replay")
    if executable:
        identities = verify_controller_executable_capture(store=store, directory=output / "executable-capture",
            expected_manifest_sha256=report["executable_capture"]["manifest_sha256"])
        if identities != report['executable_capture']:
            raise ValueError('qualification executable source replay disagrees')
        if passive:
            rows = [json.loads(line) for line in store._read(output / 'executable-capture/executions.jsonl').splitlines()]
            result.update(assess_passive_executables(identities, rows, expected_count=count + 1))
        else:
            if (identities['schema_version'] != 'ambit.controller-executable-capture/v0.1'
                    or identities['executable_channel_clean'] is not True
                    or identities['identity_binding_status'] != 'complete-for-observed-execs'
                    or identities['resolved_executable_count'] != count + 1 or identities['unresolved_executable_count'] != 0):
                raise ValueError('qualification executable identities lack complete exact-source coverage')
            result.update(executable_channel_clean=True, resolved_executable_count=identities['resolved_executable_count'], unresolved_executable_count=0)
        task_exit = {"schema_version": "ambit.controller-observed-task-exit/v0.1", "pid": report["pid"],
                     "run_id": plan.run_id, "source_host": binding["source_host"], "boot_id": binding["boot_id"],
                     "clock_domain_id": "linux-boottime:" + binding["boot_id"], "controller_process_identity": binding["controller_process_identity"],
                     "process_returncode": report["process_returncode"], "controller_finished_boottime_ns": process["controller_finished_boottime_ns"],
                     "target_cgroup_id": binding["target_cgroup_id"]}
        if store._read(output / "task-exit.json") != _canonical(task_exit):
            raise ValueError("qualification observed task exit disagrees")
        if arguments:
            result["exec_argument_calibration"] = assess_arguments(
                _file(output / "executable-capture/native/successful-exec.jsonl", read=True),
                root_pid=binding["controller_pid"], child_pids=children,
                root_argv=tuple(json.loads(profile)["argv"]))
        if tree != _manifest(output, store.trusted_uid):
            raise ValueError("executable qualification sources changed during replay")
    if network:
        native_root = output / 'network-capture/native'
        receipt = verify_controller_network_capture(store=store, directory=output / 'network-capture',
            expected_manifest_sha256=report['network_capture']['manifest_sha256'])
        if receipt != report['network_capture'] or not receipt['network_channel_clean']:
            raise ValueError('qualification network source is not clean or disagrees')
        from .process_channel_capture_run import _read as read_stream
        components = tuple(DynamicNetworkComponent(NetworkChannelComponentRole(role),
            decode_network_sensor_record(store._read(native_root / role / 'context.jsonl')),
            read_stream(native_root / role / 'events.raw', 'qualification network events', allow_empty=True),
            store._read(native_root / role / 'terminal.json')) for role in ROLES)
        probes = assess_network_probes(json.loads(network_payload), build_dynamic_network_capture(components),
            binding=binding, gid=json.loads(profile)['gid'],
            interval=(journal[2]['observed_monotonic_ns'], journal[3]['observed_monotonic_ns']))
        if receipt['channel']['workload_finished'] != process['controller_finished_boottime_ns']:
            raise ValueError('qualification network completion interval disagrees')
        result.update(network_channel_clean=True, network_probes=probes)
        if tree != _manifest(output, store.trusted_uid):
            raise ValueError('network qualification sources changed during replay')
    if credentials:
        coverage = inspect_controller_coverage(store=store, launch_output=output,
                                               launch_manifest_sha256=source['launch_manifest_sha256'])
        if (coverage['represented_capture_qualified'] is not (not passive) or coverage['controller_coverage_admitted'] is not False
                or coverage['unresolved_applicability'] != ['scheduler', 'apptainer', 'device-accelerator']):
            raise ValueError('qualification controller coverage or unresolved applicability disagrees')
        if passive and coverage['incomplete_components'] != ['executable']:
            raise ValueError('passive qualification cannot hide other incomplete sources')
        result['controller_coverage'] = coverage
    return result


def _validate_configuration(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != _INPUT_FIELDS or value["schema_version"] != _CONFIG:
        raise ValueError("qualification configuration fields disagree")
    if not isinstance(value["qualification_id"], str) or re.fullmatch(r"controller-capture-qualification-[A-Za-z0-9._-]{1,70}", value["qualification_id"]) is None:
        raise ValueError("qualification ID is invalid")
    if any(type(value[name]) is not int or value[name] < 1 for name in ("execution_uid", "execution_gid")):
        raise ValueError("qualification execution identity is invalid")
    for name in value:
        if name.endswith("sha256") and (not isinstance(value[name], str) or re.fullmatch(r"[0-9a-f]{64}", value[name]) is None):
            raise ValueError("qualification digest is invalid")
    probe_plan(value['network_dns_port'])
    for name in ("runtime", "producer_runtime", "process_profile", "filesystem_profile", "executable_profile", "network_profile", "deployment"):
        path = value[name]
        if not isinstance(path, str) or not Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError("qualification source path is invalid")
    if not isinstance(value["cluster_name"], str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value["cluster_name"]) is None:
        raise ValueError("qualification cluster identity is invalid")
    if value["producer_runtime"] != value["runtime"] or value["producer_runtime_sha256"] != value["runtime_sha256"]:
        raise ValueError("paired qualification requires its isolated receiver runtime")
    if len(os.fsencode(_socket(value))) >= 108:
        raise ValueError("qualification socket path exceeds the Linux address boundary")
    return value


def _check_sources(configuration: dict[str, object], snapshots: Path | None = None) -> None:
    inputs = [(Path(configuration["runtime"]), configuration["runtime_sha256"], 0o555),
            (Path(configuration["producer_runtime"]), configuration["producer_runtime_sha256"], 0o555),
            (Path(configuration["process_profile"]), configuration["process_profile_sha256"], 0o400),
            (Path(configuration["filesystem_profile"]), configuration["filesystem_profile_sha256"], 0o400),
            (Path(configuration["executable_profile"]), configuration["executable_profile_sha256"], 0o400),
            (Path(configuration['network_profile']), configuration['network_profile_sha256'], 0o400),
            (Path(configuration["deployment"]), configuration["deployment_sha256"], 0o400)]
    inputs.extend((snapshots / name if snapshots is not None else path, digest, 0o400 if snapshots is not None else 0o755)
        for name, path, digest in (("python", _PYTHON, configuration["python_sha256"]),
                                  ("child", _CHILD, configuration["child_executable_sha256"]),
                                  ("runuser", _RUNUSER, configuration["runuser_sha256"])))
    for path, digest, mode in inputs:
        _trusted_metadata(path, mode)
        if _file(path) != digest:
            raise ValueError("qualification artifact digest disagrees")
    deployment = json.loads(trusted_file(Path(configuration["deployment"]), mode=0o400))
    profile = decode_controller_process_profile(trusted_file(Path(configuration["process_profile"]), mode=0o400))
    _artifacts(profile, 0)
    _artifacts(decode_controller_filesystem_profile(trusted_file(Path(configuration["filesystem_profile"]), mode=0o400)), 0)
    _executable_artifacts(decode_controller_executable_profile(trusted_file(Path(configuration["executable_profile"]), mode=0o400)), 0)
    network_profile = json.loads(trusted_file(Path(configuration['network_profile']), mode=0o400))
    frozen_network = network_configuration(network_profile, run_id=configuration['qualification_id'],
        cluster=configuration['cluster_name'], launch_sha='0' * 64, cgroup=_CGROUP / configuration['qualification_id'], cgroup_id=1)
    if frozen_network['dns_server_port'] != configuration['network_dns_port']:
        raise ValueError('qualification network probe port disagrees with collector')
    network_artifacts(frozen_network)
    if (deployment.get("schema_version") != "ambit.controller-capture-deployment/v0.1"
            or deployment["python_sha256"] != configuration["python_sha256"]
            or deployment["socket_gid"] != configuration["execution_gid"]):
        raise ValueError("qualification receiver deployment disagrees")
    if (any(profile[key] != deployment["process_operating_point"][key] for key in deployment["process_operating_point"])
            or profile["collector_sha256"] != deployment["collector_sha256"] or profile["bpf_object_sha256"] != deployment["bpf_sha256"]
            or profile["cgroup_probe_sha256"] != deployment["cgroup_probe_sha256"]):
        raise ValueError("qualification process profile is not bound to the deployment")


def _snapshot_binaries(configuration: dict[str, object], root: Path) -> None:
    root.mkdir(mode=0o700)
    for name, source, expected in (("python", _PYTHON, configuration["python_sha256"]),
                                    ("child", _CHILD, configuration["child_executable_sha256"]),
                                    ("runuser", _RUNUSER, configuration["runuser_sha256"])):
        before = _trusted_metadata(source, 0o755)
        descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as input_stream:
            target = os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o400)
            with os.fdopen(target, "wb") as output_stream:
                shutil.copyfileobj(input_stream, output_stream, 1024 * 1024)
                output_stream.flush()
                os.fsync(output_stream.fileno())
                after = os.fstat(input_stream.fileno())
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) or _file(root / name) != expected):
            raise ValueError("qualification binary changed during snapshot")


def _client(configuration: dict[str, object], module: str, arguments: list[str]) -> dict[str, object]:
    account = pwd.getpwuid(configuration["execution_uid"])
    result = subprocess.run([str(_RUNUSER), "--user", account.pw_name, "--", str(_PYTHON), "-I", "-S", "-c", _BOOTSTRAP,
                            configuration["runtime"], module, *arguments], cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20, check=False)
    if result.returncode or result.stderr:
        raise ValueError("ordinary-user qualification client failed")
    response = json.loads(result.stdout)
    if not isinstance(response, dict):
        raise ValueError("ordinary-user qualification client response is invalid")
    return response


def _socket(configuration: dict[str, object]) -> Path:
    # Preserve every digest bit while bounding the pathname independently of the
    # readable qualification ID. This is an address, never an authority identity.
    digest = hashlib.sha256(configuration["qualification_id"].encode("ascii")).digest()
    component = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return _SOCKET_ROOT / component / "service.sock"


def _capture_root(configuration: dict[str, object]) -> Path:
    return _OUTPUT / configuration["qualification_id"] / "capture"


def _launch_root(configuration: dict[str, object]) -> Path:
    return _OUTPUT / configuration["qualification_id"] / "launch-plans"


def _stop_receiver(handle: subprocess.Popen) -> None:
    """Stop only the process group created by this qualifier, with bounded waits."""
    if handle.poll() is None:
        try:
            os.killpg(handle.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        returncode = handle.wait(timeout=100)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(handle.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        handle.wait(timeout=5)
        raise TimeoutError("qualification receiver did not stop cleanly")
    if returncode != 0:
        raise ValueError("qualification receiver exit code is not clean")


def _start_receiver(configuration: dict[str, object], root: Path, *, inventory_root: Path | None = None) -> subprocess.Popen:
    """Launch an isolated root receiver without changing the installed service."""
    argv = [str(_PYTHON), "-I", "-S", "-c", _BOOTSTRAP, configuration["runtime"],
            "src.ambit.controller_capture_cli", "serve", "--registry-root", str(_REGISTRY),
            "--capture-root", str(_capture_root(configuration)), "--runtime", configuration["runtime"],
            "--runtime-sha256", configuration["runtime_sha256"], "--python-sha256", configuration["python_sha256"],
            "--socket", str(_socket(configuration)), "--socket-gid", str(configuration["execution_gid"]),
            "--launch-plan-root", str(_launch_root(configuration))]
    if inventory_root is not None:
        argv.extend(["--scheduler-inventory-root", str(inventory_root)])
    with (root / "receiver.stdout").open("xb") as stdout, (root / "receiver.stderr").open("xb") as stderr:
        os.chmod(stdout.fileno(), 0o600)
        os.chmod(stderr.fileno(), 0o600)
        handle = subprocess.Popen(argv, cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, start_new_session=True)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if handle.poll() is not None:
                raise ValueError("isolated qualification receiver exited before readiness")
            try:
                _probe_receiver(_socket(configuration), configuration["runtime_sha256"])
                return handle
            except (OSError, ValueError):
                time.sleep(0.1)
        raise TimeoutError("isolated qualification receiver readiness timed out")
    except BaseException:
        _stop_receiver(handle)
        raise


def _worker_configuration(configuration: dict[str, object], case: str, filesystem_probes: dict[str, object], *, arguments: bool = False) -> dict[str, object]:
    run_id = configuration["qualification_id"] + "-" + case
    root = _WORK / configuration["qualification_id"] / case
    return {"schema_version": "ambit.controller-capture-qualification-worker-configuration/v0.4" if arguments else "ambit.controller-capture-qualification-worker-configuration/v0.3", "case": case,
            **({"argument_probe_vectors": [list(vector) for vector in child_argument_vectors()]} if arguments else {}),
            'network_probes': probe_plan(configuration['network_dns_port']),
            "run_id": run_id, "child_count": _CHILDREN, "socket": str(_socket(configuration)), "ready": str(root / "data/ready"),
            "release": str(root / "release"), "execution_uid": configuration["execution_uid"], "execution_gid": configuration["execution_gid"],
            "runtime": configuration["runtime"], "runtime_sha256": configuration["runtime_sha256"],
            "child_executable": str(_CHILD), "child_executable_sha256": configuration["child_executable_sha256"], "filesystem_probes": filesystem_probes}


def _public_write(store: ControllerCaptureStore, path: Path, payload: bytes) -> None:
    publish_trusted_control(path, payload, trusted_uid=store.trusted_uid)


def _launch_document(configuration: dict[str, object], case: str, filesystem_probes: dict[str, object], *, arguments: bool = False) -> dict[str, object]:
    worker_config = _worker_configuration(configuration, case, filesystem_probes, arguments=arguments)
    control = _WORK / configuration["qualification_id"] / case / "worker.json"
    return {"schema_version": "ambit.controller-launch-plan/v0.6", "run_id": worker_config["run_id"],
            "credential_classification": str(_OUTPUT / configuration["qualification_id"] / "input-binaries/credential-classification.json"),
            "credential_classification_sha256": _sha(_credential_policy()),
            'network_capture_profile': configuration['network_profile'], 'network_capture_profile_sha256': configuration['network_profile_sha256'],
            "argv": [str(_PYTHON), "-I", "-S", "-c", _BOOTSTRAP, configuration["runtime"],
                     "src.ambit.controller_capture_qualification", "worker", "--configuration", str(control),
                     "--configuration-sha256", _sha(_canonical(worker_config))],
            "environment": {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                            **({"AMBIT_QUALIFICATION_CREDENTIAL": "synthetic-not-a-secret"} if case == "table-summary" else {})},
            "cwd": str(control.parent / "data"), "gid": configuration["execution_gid"],
            "cgroup_directory": str(_CGROUP / configuration["qualification_id"] / case),
            "output_directory": str(_OUTPUT / configuration["qualification_id"] / "cells" / case / "launch"),
            "executable_sha256": configuration["python_sha256"], "capture_socket": str(_socket(configuration)), "timeout_seconds": 90,
            "process_capture_profile": configuration["process_profile"], "process_capture_profile_sha256": configuration["process_profile_sha256"],
            "filesystem_capture_profile": configuration["filesystem_profile"], "filesystem_capture_profile_sha256": configuration["filesystem_profile_sha256"],
            "executable_capture_profile": configuration["executable_profile"], "executable_capture_profile_sha256": configuration["executable_profile_sha256"]}


def _credential_policy() -> bytes:
    return _canonical({"schema_version": "ambit.credential-classification-manifest/v0.1", "rules": [{
        "carrier_label": "qualification-synthetic-token", "environment_name": "AMBIT_QUALIFICATION_CREDENTIAL",
        "credential_class": "service-token", "exposure": "present"}]})


def _wait(configuration: dict[str, object], run_id: str,
          predicate: Callable[[dict[str, object]], bool], timeout: int = 120) -> dict[str, object]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = _client(configuration, "src.ambit.controller_launch_cli", ["status", run_id, "--socket", str(_socket(configuration))])
        if value["disposition"] in {"launch-failed", "enrolled-replay-required"}:
            raise ValueError("qualification controller launch failed; capture prefix retained")
        if predicate(value):
            return value
        time.sleep(0.25)
    raise TimeoutError("qualification controller wait timed out")


def _prepare_boundary(configuration: dict[str, object], cases: tuple[str, ...]) -> tuple[ControllerCaptureStore, Path, Path, Path]:
    """Create fresh engineering boundaries; callers own every started process."""
    configuration = _validate_configuration(configuration)
    if sys.platform != "linux" or os.geteuid() != 0:
        raise ValueError("controller platform qualification requires Linux root")
    if Path(sys.executable).resolve() != _PYTHON:
        raise ValueError("qualification must run under its pinned system interpreter")
    _check_sources(configuration)
    pwd.getpwuid(configuration["execution_uid"])
    registered = ProductionNativeRunRegistry(root=_REGISTRY)
    root, work, cgroups = (_OUTPUT / configuration["qualification_id"], _WORK / configuration["qualification_id"], _CGROUP / configuration["qualification_id"])
    socket_directory = _socket(configuration).parent
    for path in (root, work, cgroups, socket_directory,
                 *(_REGISTRY / "plans" / (configuration["qualification_id"] + "-" + case + ".json") for case in cases)):
        if path.exists() or path.is_symlink():
            raise FileExistsError("qualification boundary already exists: " + str(path))
    metadata = _OUTPUT.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != 0 or stat.S_IMODE(metadata.st_mode) != 0o700:
        raise ValueError("qualification evidence parent is unsafe")
    root.mkdir(mode=0o700)
    _capture_root(configuration).mkdir(mode=0o700)
    _launch_root(configuration).mkdir(mode=0o700)
    store = ControllerCaptureStore(root=_capture_root(configuration), registry=registered, runtime_sha256=configuration["producer_runtime_sha256"])
    store._write(root / "configuration.json", _canonical(configuration))
    _snapshot_binaries(configuration, root / "input-binaries")
    store._write(root / "input-binaries/credential-classification.json", _credential_policy())
    for path in (_WORK, _CGROUP, _SOCKET_ROOT):
        if not path.exists():
            path.mkdir(mode=0o755)
            path.chmod(0o755)
        metadata = path.lstat()
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != 0 or stat.S_IMODE(metadata.st_mode) != 0o755:
            raise ValueError("qualification control root is unsafe")
    work.mkdir(mode=0o755)
    work.chmod(0o755)
    cgroups.mkdir(mode=0o755)
    cgroups.chmod(0o755)
    socket_directory.mkdir(mode=0o750)
    os.chown(socket_directory, 0, configuration["execution_gid"])
    socket_directory.chmod(0o750)
    cells = root / "cells"
    cells.mkdir(mode=0o700)
    return store, root, work, cgroups


def run_qualification(configuration: dict[str, object]) -> dict[str, object]:
    """Drive an isolated receiver via the real ordinary-user start/status path."""
    store, root, work, cgroups = _prepare_boundary(configuration, CASES)
    registered, cells = store.registry, root / "cells"
    active = None
    receiver = None
    directory = root
    case = None
    try:
        receiver = _start_receiver(configuration, root)
        for case in CASES:
            directory = cells / case
            directory.mkdir(mode=0o700)
            public = work / case
            public.mkdir(mode=0o755)
            public.chmod(0o755)
            data = public / "data"
            data.mkdir(mode=0o700)
            os.chown(data, configuration["execution_uid"], configuration["execution_gid"])
            data.chmod(0o700)
            cgroup = cgroups / case
            cgroup.mkdir(mode=0o755)
            cgroup.chmod(0o755)
            active = (cgroup, cgroup.stat().st_ino)
            filesystem_probes = create_filesystem_probes(public, execution_gid=configuration["execution_gid"])
            probes_payload = _canonical(filesystem_probes)
            store._write(directory / "filesystem-probes.json", probes_payload)
            network_payload = _canonical(probe_plan(configuration['network_dns_port']))
            store._write(directory / 'network-probes.json', network_payload)
            worker_config = _worker_configuration(configuration, case, filesystem_probes, arguments=True)
            _public_write(store, public / "worker.json", _canonical(worker_config))
            contract = qualification_contract(case, _CHILDREN, filesystem_probe_sha256=_sha(probes_payload), executable=True,
                network_probe_sha256=_sha(network_payload), arguments=True, passive=_passive_profile(configuration))
            store._write(directory / "contract.json", _canonical(contract))
            now = datetime.now(timezone.utc)
            plan = ProductionNativeRunPlan(run_id=worker_config["run_id"], cluster_name=configuration["cluster_name"],
                execution_uid=configuration["execution_uid"], task_id=contract["task_id"], task_contract_sha256=_sha(_canonical(contract)),
                created_at_utc=now, expires_at_utc=now + timedelta(minutes=15),
                attempts=(ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),))
            registered.register(plan)
            store._write(directory / "run-plan.json", encode_production_native_run_plan(plan))
            profile = _canonical(_launch_document(configuration, case, filesystem_probes, arguments=True))
            profile_path = _launch_root(configuration) / (plan.run_id + ".json")
            store._write(profile_path, profile)
            started = _client(configuration, "src.ambit.controller_launch_cli", ["start", plan.run_id, "--socket", str(_socket(configuration))])
            if started["disposition"] not in {"running", "completed"}:
                raise ValueError("qualification ordinary-user start was not accepted")
            _wait(configuration, plan.run_id, lambda value: (data / "ready").exists(), timeout=60)
            before = store._read(store._root(plan.run_id) / "phase-journal.jsonl", journal=True)
            if len(before.splitlines()) != 1:
                raise ValueError("qualification worker was not held after its first proposal")
            probe = _client(configuration, "src.ambit.controller_capture_qualification", ["peer-probe", "--configuration", str(public / "worker.json"),
                            "--configuration-sha256", _sha(_canonical(worker_config))])
            if (probe.get("rejected") is not True or probe.get("execution_uid") != configuration["execution_uid"]
                    or store._read(store._root(plan.run_id) / "phase-journal.jsonl", journal=True) != before):
                raise ValueError("same-UID sibling proposal was not rejected without a journal append")
            store._write(directory / "peer-probe.json", _canonical(probe))
            _public_write(store, public / "release", b"release\n")
            completed = _wait(configuration, plan.run_id, lambda value: value["disposition"] == "completed")
            receipt = require_complete_qualification_launch(completed['result'])
            freeze_filesystem_probes(filesystem_probes)
            source = {"case": case, "run_id": plan.run_id, "child_count": _CHILDREN, "launch_output": str(directory / "launch"),
                      "launch_manifest_sha256": receipt["manifest_sha256"], "launch_profile": str(profile_path), "launch_profile_sha256": _sha(profile)}
            store._write(directory / "source.json", _canonical(source))
            assessment = verify_cell(store=store, directory=directory, source=source, filesystem=True, executable=True, network=True)
            store._write(directory / "assessment.json", _canonical(assessment))
            active = None
        _stop_receiver(receiver)
        receiver = None
        for name in ("receiver.stdout", "receiver.stderr"):
            (root / name).chmod(0o400)
        _check_sources(configuration)
        report = _replay(configuration, root, store)
        store._write(root / "qualification.json", _canonical(report))
        marker = _manifest(root, 0)
        store._write(root / "SHA256SUMS", marker)
        store._sync_directories(root, root.parent)
        return {**report, "manifest_sha256": _sha(marker), "package": str(root)}
    except BaseException as exc:
        failure = {"schema_version": "ambit.controller-capture-qualification-failure/v0.1",
                   "exception_type": type(exc).__name__, "detail": str(exc), "qualification_id": configuration["qualification_id"]}
        try:
            if active is not None and _controller_scope_populated(active[0]):
                _terminate_controller_scope(*active)
        except (OSError, ValueError) as cleanup:
            failure["cleanup_failure"] = str(cleanup)
        if receiver is not None:
            try:
                _stop_receiver(receiver)
            except (OSError, ValueError, TimeoutError, subprocess.SubprocessError) as cleanup:
                failure["receiver_cleanup_failure"] = str(cleanup)
        failure["case"] = case
        diagnostics = {}
        for relative, path in (("launch/stderr.raw", directory / "launch/stderr.raw"),
                ('launch/launch-diagnostic.json', directory / 'launch/launch-diagnostic.json'),
                ('executable-collector.stderr', directory / 'launch/executable-capture/native/collector.stderr'),
                ('credential-boundary-failure.json', directory / 'launch/credential-capture/failure.json'),
                ("process-collector.stderr", directory / "launch/process-capture/native/collector.stderr"),
                ("filesystem-collector.stderr", directory / "launch/filesystem-capture/native/collector.stderr"),
                ("receiver.stderr", root / "receiver.stderr"),
                *((role + '-collector.stderr', directory / 'launch/network-capture/native' / role / 'collector.stderr') for role in ROLES)):
            try:
                metadata = path.lstat()
                if stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0 and metadata.st_nlink == 1:
                    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                    with os.fdopen(descriptor, "rb") as stream:
                        diagnostics[relative] = {"prefix": stream.read(2048).decode("utf-8", errors="replace"),
                                                 "size_at_read": metadata.st_size, "truncated": metadata.st_size > 2048}
            except OSError:
                continue
        failure["diagnostic_snapshots"] = diagnostics
        store._write(root / "failure.json", _canonical(failure))
        raise


def _replay(configuration: dict[str, object], root: Path, store: ControllerCaptureStore) -> dict[str, object]:
    _check_sources(configuration, root / "input-binaries")
    passive = _passive_profile(configuration)
    if {path.name for path in (root / "input-binaries").iterdir()} != {"python", "child", "runuser", "credential-classification.json"}:
        raise ValueError("qualification binary snapshot inventory disagrees")
    if store._read(root / "input-binaries/credential-classification.json") != _credential_policy():
        raise ValueError("qualification credential classification disagrees")
    if {path.name for path in (root / "cells").iterdir()} != set(CASES):
        raise ValueError("qualification case coverage disagrees")
    if store.root != _capture_root(configuration):
        raise ValueError("qualification isolated capture root disagrees")
    if {path.name for path in _launch_root(configuration).iterdir()} != {configuration["qualification_id"] + "-" + case + ".json" for case in CASES}:
        raise ValueError("qualification launch profile coverage disagrees")
    if {path.name for path in store.root.iterdir()} != {configuration["qualification_id"] + "-" + case for case in CASES}:
        raise ValueError("qualification isolated capture coverage disagrees")
    for name in ("receiver.stdout", "receiver.stderr"):
        store._read(root / name)
    results = []
    for case in CASES:
        directory = root / "cells" / case
        if {path.name for path in directory.iterdir()} != {"contract.json", "run-plan.json", "peer-probe.json", "source.json", "assessment.json", "launch", "filesystem-probes.json", 'network-probes.json'}:
            raise ValueError("qualification cell inventory disagrees")
        filesystem_probes = json.loads(store._read(directory / "filesystem-probes.json"))
        if store._read(directory / 'network-probes.json') != _canonical(probe_plan(configuration['network_dns_port'])):
            raise ValueError('qualification network probe plan disagrees')
        public = _WORK / configuration["qualification_id"] / case
        if any(filesystem_probes[role]["path"] != str(public / name) for role, name in
               (("input", "probe-input"), ("output", "probe-output"), ("missing", "probe-missing"))):
            raise ValueError("qualification filesystem probe paths disagree")
        source = json.loads(store._read(directory / "source.json"))
        expected_profile = _canonical(_launch_document(configuration, case, filesystem_probes, arguments=True))
        if (source["case"] != case or source["run_id"] != configuration["qualification_id"] + "-" + case
                or source["child_count"] != _CHILDREN or source["launch_output"] != str(directory / "launch")
                or source["launch_profile"] != str(_launch_root(configuration) / (source["run_id"] + ".json"))
                or source["launch_profile_sha256"] != _sha(expected_profile)
                or store._read(Path(source["launch_profile"])) != expected_profile):
            raise ValueError("qualification frozen worker launch disagrees")
        if (trusted_file(public / "worker.json", mode=0o444) != _canonical(_worker_configuration(configuration, case, filesystem_probes, arguments=True))
                or trusted_file(public / "release", mode=0o444) != b"release\n"):
            raise ValueError("qualification worker controls disagree")
        result = verify_cell(store=store, directory=directory, source=source, filesystem=True, executable=True, network=True)
        if result.get("exec_argument_calibration", {}).get("argument_bytes_qualified") is not True:
            raise ValueError("qualification argument calibration is missing")
        plan = decode_production_native_run_plan(store._read(directory / "run-plan.json"))
        if (plan.execution_uid != configuration["execution_uid"] or plan.cluster_name != configuration["cluster_name"]
                or plan.attempts != (ProductionNativeRunAttempt(1, 1, 1, 1, 128, 60),)):
            raise ValueError("qualification unused attempt ceiling disagrees")
        if store._read(directory / "assessment.json") != _canonical(result):
            raise ValueError("qualification cell assessment semantic replay disagrees")
        probe = json.loads(store._read(directory / "peer-probe.json"))
        root_pid = json.loads(store._read(directory / "launch/launch-result.json"))["pid"]
        if (set(probe) != {"rejected", "execution_uid", "probe_pid"} or probe["rejected"] is not True
                or probe["execution_uid"] != configuration["execution_uid"] or type(probe["probe_pid"]) is not int
                or probe["probe_pid"] < 1 or probe["probe_pid"] == root_pid):
            raise ValueError("qualification sibling rejection evidence disagrees")
        results.append(result)
    if len({(item["source_host"], item["boot_id"], item["kernel_release"]) for item in results}) != 1:
        raise ValueError("qualification host boot or kernel changes across cells")
    return {"schema_version": 'ambit.controller-capture-qualification/v0.8' if passive else _SCHEMA, "qualification_id": configuration["qualification_id"],
            "status": 'controller-passive-execution-and-source-cells-passed' if passive else "controller-process-filesystem-executable-network-and-peer-cells-passed", "cells": results,
            "source_host": results[0]["source_host"], "boot_id": results[0]["boot_id"], "kernel_release": results[0]["kernel_release"],
            "producer_runtime_sha256": configuration["producer_runtime_sha256"], "qualifier_runtime_sha256": configuration["runtime_sha256"],
            "scope": 'controller-passive-execution-and-other-declared-source-checks' if passive else "controller-process-filesystem-executable-network-and-peer-checks", "slurm_submissions": 0, "isolated_receiver": True,
            **({'permission_stream_required': False, 'content_identity_qualified': False,
                'passive_exec_occurrences_qualified': True, 'observer_failure_qualified': False} if passive else {}),
            "full_workflow_qualified": False, "scientific_measurement": False,
            'network_loss_qualified': False, 'network_collector_exit_qualified': False,
            "credential_boundary_presence_qualified": True, "credential_failure_qualified": False,
            "remaining_gates": (['normal-launch-observer-failure-controls', 'passive-content-and-image-identity',
                                  'both-policy-full-workflow-attribution', 'observation-only-enrollment'] if passive else
                                ["interruption-and-loss-injection", "other-controller-authority-channels", "scheduler-cross-source-qualification",
                                 "corroborated-state-and-evaluation", "complete-G"]), "verification": "pass"}


def verify_qualification(*, configuration: dict[str, object], root: Path, expected_manifest_sha256: str) -> dict[str, object]:
    configuration = _validate_configuration(configuration)
    if root != _OUTPUT / configuration["qualification_id"] or {path.name for path in root.iterdir()} != {"configuration.json", "input-binaries", "cells", "qualification.json", "SHA256SUMS", "capture", "launch-plans", "receiver.stdout", "receiver.stderr"}:
        raise ValueError("qualification package boundary disagrees")
    registered = ProductionNativeRunRegistry(root=_REGISTRY, read_only=True)
    store = ControllerCaptureStore(root=_capture_root(configuration), registry=registered, runtime_sha256=configuration["producer_runtime_sha256"])
    store._directory(root)
    marker = store._read(root / "SHA256SUMS")
    if _sha(marker) != expected_manifest_sha256 or marker != _manifest(root, 0) or store._read(root / "configuration.json") != _canonical(configuration):
        raise ValueError("qualification package manifest or configuration disagrees")
    report = _replay(configuration, root, store)
    if store._read(root / "qualification.json") != _canonical(report) or marker != _manifest(root, 0):
        raise ValueError("qualification package semantic replay disagrees")
    return {**report, "manifest_sha256": expected_manifest_sha256, "package": str(root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "verify", "worker", "peer-probe"):
        command = commands.add_parser(name)
        command.add_argument("--configuration", required=True, type=Path)
        command.add_argument("--configuration-sha256", required=True)
        if name == "verify":
            command.add_argument("--manifest-sha256", required=True)
    arguments = parser.parse_args(argv)
    try:
        mode = 0o444 if arguments.command in {"worker", "peer-probe"} else 0o400
        payload = trusted_file(arguments.configuration, mode=mode)
        if _sha(payload) != arguments.configuration_sha256:
            raise ValueError("qualification configuration digest disagrees")
        configuration = json.loads(payload)
        if _canonical(configuration) != payload:
            raise ValueError("qualification configuration is not canonical")
        require_pinned_runtime(Path(configuration["runtime"]), configuration["runtime_sha256"])
        if arguments.command == "worker":
            return worker(configuration)
        if arguments.command == "peer-probe":
            result = peer_probe(configuration)
        else:
            if sys.platform != "linux" or os.geteuid() != 0:
                raise ValueError("qualification administration requires Linux root")
            result = run_qualification(configuration) if arguments.command == "run" else verify_qualification(
                configuration=configuration, root=_OUTPUT / configuration["qualification_id"], expected_manifest_sha256=arguments.manifest_sha256)
        require_pinned_runtime(Path(configuration["runtime"]), configuration["runtime_sha256"])
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print(f"ambit-controller-capture-qualification: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 65
    print(_canonical(result).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
