"""Attribute retained positive activity in one NOAA observer replay."""

from __future__ import annotations

import base64
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from src.ambit.filesystem_sensor_abi import (
    FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record, project_filesystem_open_event,
)
from src.ambit.network_dns_dynamic_capture import decode_dynamic_dns_records, project_dynamic_dns_record
from src.ambit.network_socket_operation_v03 import NetworkSocketOperationRecordV03
from src.ambit.network_socket_record_decoder import decode_network_socket_record, socket_record_bytes
from src.ambit.observer_capture_replay import _manifest_members
from src.ambit.observer_reconstructed_audit import _VerifiedPayloads
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from src.ambit.schemas.network_operation_records import derive_network_socket_identity
from src.ambit.schemas.process_sensor_records import ExitEvent, ForkEvent, ProcessLifecycleEvent
from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from src.ambit.slurm_observer_notice import decode_slurm_observer_notice
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from src.ambit.storage.jsonl_filesystem_operations import encode_filesystem_operation_record
from src.ambit.storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record
from src.ambit.storage.jsonl_network_operations import encode_network_operation_record
from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream


@dataclass(frozen=True)
class Actor:
    role: str
    host: str
    boot_id: str
    pid: int
    begin_ns: int
    end_ns: int
    birth_floor_ns: int
    argv: tuple[bytes, ...]
    job: int | None
    step: int | None
    rank: int | None
    files: tuple[bytes, ...]
    trial: str | None = None
    launcher: Actor | None = None
    science_begin_ns: int | None = None
    use_exit_bound: bool = False


def match_lifetime(actor: Actor, process: tuple[ProcessLifecycleEvent, ...],
                   executions: tuple[TrustedSuccessfulExecObservation, ...]) -> tuple[
                       ProcessLifecycleEvent, TrustedSuccessfulExecObservation, ProcessLifecycleEvent]:
    births = [event for event in process if isinstance(event.event, ForkEvent)
              and event.event.child_pid == actor.pid
              and actor.birth_floor_ns <= event.common.boot_ns <= actor.end_ns]
    exits = [event for event in process if isinstance(event.event, ExitEvent)
             and event.event.pid == actor.pid and actor.birth_floor_ns <= event.common.boot_ns]
    if len(births) != 1 or not exits or births[0].common.boot_ns > actor.begin_ns:
        raise ValueError('native process lifetime is missing or ambiguous')
    end = min(exits, key=lambda event: event.common.boot_ns)
    if end.common.boot_ns < actor.end_ns:
        raise ValueError('native process lifetime ends before the workload witness')
    hits = [item for item in executions if item.tgid == item.exec_pid == item.old_pid == actor.pid
            and births[0].common.boot_ns <= item.boot_ns <= actor.end_ns]
    # A trusted launch can exec a wrapper before the workload, all on one PID.
    # The last image must match and remain in effect through the actor window.
    active = max(hits, key=lambda item: item.boot_ns, default=None)
    if (active is None or active.boot_ns > actor.begin_ns
            or sum(item.boot_ns == active.boot_ns for item in hits) != 1
            or active.observed_argv is None or active.observed_argv[1:] != actor.argv):
        raise ValueError('native successful exec does not identify the exact executed command')
    return births[0], active, end


def _receipt(value: dict) -> dict:
    raw = base64.b64decode(value['bytes_base64'], validate=True)
    receipt = value['json']
    if hashlib.sha256(raw).hexdigest() != value['sha256'] or json.loads(raw) != receipt:
        raise ValueError('workload receipt hash or content disagrees')
    return receipt


def _witness(begin: dict, end: dict, host: str, boot: str) -> tuple[int, int, int, int]:
    identity = ('host', 'boot_id', 'pid', 'start_ticks', 'clock_ticks_per_second')
    if (not begin or not end or any(begin[key] != end[key] for key in identity)
            or begin['host'] != host or begin['boot_id'] != boot
            or any(type(begin[key]) is not int or begin[key] <= 0 for key in identity[2:])
            or not begin['observed_boottime_ns'] < end['observed_boottime_ns']):
        raise ValueError('workload identity witnesses disagree')
    return (begin['pid'], begin['observed_boottime_ns'], end['observed_boottime_ns'],
            begin['start_ticks'] * 1_000_000_000 // begin['clock_ticks_per_second'])


def _inputs(directory: Path, dates: list[str]) -> tuple[bytes, ...]:
    if any(not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day) for day in dates):
        raise ValueError('invalid workload date')
    return tuple(os.fsencode(directory / f'oisst-avhrr-v02r01.{day.replace("-", "")}.nc') for day in dates)


def _controller_actors(package: dict, root: Path, host: str, boot: str) -> tuple[Actor, ...]:
    retained = root.parent / 'ambit-oisst-20261120t205347z'
    trial_pattern = r'((?:complete|partial)-(?:agent|fixed))'
    acts = []
    samples = []
    login_files = set()
    for name, value in package['reports'].items():
        if host == 'white-lion-login' and (journal := re.fullmatch(trial_pattern + r'/journal/\d{8}\.json', name)):
            event = _receipt(value)
            if event['process'] is not None:
                samples.append(event['process'])
            if event.get('kind') == 'archive-fetch-request':
                login_files.update(_inputs(root / journal[1] / 'cache', [event['day']]))
            continue
        worker = re.fullmatch(trial_pattern + r'/attempts/(\d{8})/worker-([0-7])\.json', name)
        if worker is None:
            continue
        receipt = _receipt(value)
        if receipt['host'] != host:
            continue
        trial, attempt_id, rank = worker.groups()
        route = receipt['route']
        if rank != str(receipt['rank']) or route not in {'direct', 'staged'}:
            raise ValueError('worker receipt path, rank or route disagrees')
        argv = (retained / 'workflow.py', 'worker', retained / 'frozen/manifest.json',
                root / trial / 'attempts' / attempt_id, route)
        files = ()
        if route == 'staged':
            cache = root / trial / 'cache'
            argv += ('--staged', cache)
            files = _inputs(cache, [item['date'] for item in receipt['days']])
        acts.append(Actor(route, host, boot, *_witness(receipt['process_begin'], receipt['process_end'], host, boot),
            tuple(map(os.fsencode, argv)), int(receipt['job_id']), int(receipt['step_id']), int(rank), files, trial))
    if samples:
        samples.sort(key=lambda sample: sample['observed_boottime_ns'])
        begin, end = samples[0], samples[-1]
        process = _witness(begin, end, host, boot)
        for sample in samples[1:-1]:
            _witness(begin, sample, host, boot)
        argv = ('-I', root / 'controller.py', 'run', retained, root, '--key-file',
                root.parent / '.config/ambit/blablador.key')
        acts.append(Actor('controller', host, boot, *process, tuple(map(os.fsencode, argv)),
            None, None, None, tuple(sorted(login_files))))
    return tuple(acts)


def _policy_actors(package: dict, root: Path, host: str, boot: str) -> tuple[Actor, ...]:
    retained = root.parent / 'ambit-oisst-20261120t205347z'
    probe = '205.167.25.171'
    study = package['study']
    trial_pattern = r'(fixed-(?:direct|staged)-[12]|agent-(?:allow|deny)-(?:[1-9]|10))'
    reports = {name: _receipt(record) for name, record in package['reports'].items() if name.endswith('.json')}
    actors = []
    if host == 'white-lion-login':
        journals: dict[str, list[dict]] = {}
        for name, item in sorted(reports.items()):
            if (match := re.fullmatch(trial_pattern + r'/journal/\d{8}\.json', name)) and item['process']:
                journals.setdefault(match[1], []).append(item)
        for trial, events in journals.items():
            first = events[0]['process']
            timed = [event for event in events if not event['kind'].startswith('slurm-accounting')]
            if len(timed) < 2:
                continue
            process = _witness(first, timed[-1]['process'], host, boot)
            for event in timed[1:-1]:
                _witness(first, event['process'], host, boot)
            argv = ('-I', root / 'controller.py', 'run', retained, root, '--study', study)
            if study == 'repeat':
                argv += ('--block', str(package['block']))
            if study in {'agent', 'repeat'}:
                argv += ('--key-file', root.parent / '.config/ambit/blablador.key')
            paths = _inputs(root / trial / 'cache', sorted({event['day'] for event in timed
                if event['kind'] in {'archive-fetch-request', 'cache-input-read'}}))
            actors.append(Actor('controller', host, boot, *process, tuple(map(os.fsencode, argv)),
                None, None, None, paths, trial))
        return tuple(actors)

    for name, launch in reports.items():
        match = re.fullmatch(trial_pattern + r'/attempts/(\d{8})/launch-([0-7])\.json', name)
        if match is None or not launch.get('launcher') or launch['launcher']['host'] != host:
            continue
        trial, attempt_id, rank_raw = match.groups()
        rank, job, step = int(rank_raw), int(launch['job_id']), int(launch['step_id'])
        route, profile = launch['route'], launch['profile']
        if rank != launch['rank'] or route not in {'direct', 'staged'} or profile not in {'allow', 'deny'}:
            raise ValueError('policy worker launch receipt disagrees with route, profile or rank')
        attempt = root / trial / 'attempts' / attempt_id
        prefix = ('-I', root / 'policy-worker.py')
        tail = (retained, attempt, probe, '--profile', profile, '--route', route)
        sample = launch['launcher']
        window = _witness(sample, {**sample, 'observed_boottime_ns': sample['observed_boottime_ns'] + 1}, host, boot)
        launcher = Actor('launcher', host, boot, *window, tuple(map(os.fsencode, prefix + ('profile-launch',) + tail)),
                         job, step, rank, (), trial, use_exit_bound=True)
        actors.append(launcher)
        policy = reports.get(str(attempt.relative_to(root) / f'policy-{rank}.json'))
        worker = reports.get(str(attempt.relative_to(root) / f'worker-{rank}.json'))
        if policy is None:
            continue
        for key in ('job_id', 'step_id', 'rank', 'route'):
            if policy[key] != launch[key] or (worker is not None and worker[key] != launch[key]):
                raise ValueError('policy worker and launcher receipts disagree')
        if policy['profile'] != profile or policy['launcher_pid'] != launcher.pid:
            raise ValueError('policy worker reports a different launcher or execution profile')
        start, end = policy['process_begin'], worker['process_end'] if worker else policy['worker']
        scope = _witness(start, end, host, boot)
        science = worker['process_begin']['observed_boottime_ns'] if worker else end['observed_boottime_ns']
        dates = [item['date'] for item in worker['days']] if worker else []
        paths = _inputs(root / trial / 'cache', dates) if route == 'staged' else ()
        actors.append(Actor(route, host, boot, *scope, tuple(map(os.fsencode, prefix + ('profile-worker',) + tail)),
            job, step, rank, paths, trial, launcher, science, use_exit_bound=worker is None))
    return tuple(actors)


def _workload_actors(package: dict, label: str, host: str, boot: str) -> tuple[Actor, ...]:
    root = Path(package['run_directory'])
    if not root.is_absolute() or '..' in root.parts or root.name != f'ambit-oisst-{label}':
        raise ValueError('workload receipts refer to a different run')
    if package.get('kind') == 'controller-pilot':
        return _controller_actors(package, root, host, boot)
    if package.get('kind') == 'policy-study':
        return _policy_actors(package, root, host, boot)
    actors = []
    argv_prefix = (str(root / 'workflow.py'),)
    manifest = str(root / 'frozen/manifest.json')
    for name, value in package['reports'].items():
        if name != 'inputs/staging-receipt.json' and not re.fullmatch(r'(direct|staged)/worker-[0-7]\.json', name):
            continue
        receipt = _receipt(value)
        if receipt['host'] != host:
            continue
        begin, end = receipt['process_begin'], receipt['process_end']
        if name == 'inputs/staging-receipt.json':
            role = 'stage'
            argv = argv_prefix + ('stage', manifest, str(root / 'inputs'))
            job = step = rank = None
            dates = receipt['fetched_dates']
        else:
            role = receipt['route']
            job, step, rank = int(receipt['job_id']), int(receipt['step_id']), receipt['rank']
            if name != f'{role}/worker-{rank}.json':
                raise ValueError('worker receipt path and rank disagree')
            argv = argv_prefix + ('worker', manifest, str(root / role), role)
            dates = []
            if role == 'staged':
                argv += ('--staged', str(root / 'inputs'))
                dates = [item['date'] for item in receipt['days']]
        files = _inputs(root / 'inputs', dates)
        actors.append(Actor(role, host, boot, *_witness(begin, end, host, boot),
                            tuple(map(os.fsencode, argv)), job, step, rank, files))
    return tuple(actors)


def _rank_entry(actor: Actor, notices: tuple[dict, ...], birth: int, execution: int) -> int | None:
    if actor.job is None:
        return None
    hits = []
    for item in notices:
        notice = item['notice']
        if (notice['action'], notice['job_id'], notice['step_id'], notice['global_task_id'], notice['task_pid']) != (
                'rank-entry', actor.job, actor.step, actor.rank, actor.pid):
            continue
        raw = bytes.fromhex(item['raw_notice_hex'])
        if (hashlib.sha256(raw).hexdigest() != item['raw_notice_sha256'] or decode_slurm_observer_notice(raw) != notice
                or item['source_host'] != actor.host or item['boot_id'] != actor.boot_id
                or item['peer']['uid'] != 0 or item['peer']['pid'] != actor.pid
                or notice['clock_kind'] != 'boottime' or not birth <= notice['callback_ns'] <= execution):
            continue
        hits.append(notice['notice_sequence'])
    if len(hits) != 1:
        raise ValueError('authenticated Slurm rank-entry witness is missing or ambiguous')
    return hits[0]


def _records(payload: bytes, width: int):
    if len(payload) % width:
        raise ValueError('retained stream ends inside a native record')
    for offset in range(0, len(payload), width):
        yield offset // width + 1, payload[offset:offset + width]


def transfer_supports_connection(connection: dict, transfer: NetworkSocketOperationRecordV03) -> bool:
    endpoint = transfer.remote_endpoint
    return (transfer.operation in {NetworkOperation.SEND, NetworkOperation.RECEIVE}
            and transfer.transport is NetworkTransport.TCP and transfer.result_errno == 0
            and transfer.bytes_transferred is not None and transfer.bytes_transferred > 0
            and transfer.socket_cookie == connection['socket_cookie']
            and transfer.network_namespace_inode == connection['network_namespace']
            and transfer.entry_boot_ns >= connection['connect_exit_boottime_ns']
            and endpoint is not None and endpoint.address == connection['address'].encode('ascii')
            and endpoint.port == connection['port'])


def analyze(label: str, workload: dict, replay: Path, observer_report: dict, archive_report: dict,
            *, normalized: bool = False, require_local_host: bool = True) -> dict:
    """Keep unresolved actors, native closure and the observed operations separate."""
    if not re.fullmatch(r'[a-z0-9-]{1,30}', label) or replay.name != f'obs-replay-oisst-{label}':
        raise ValueError('invalid NOAA replay label')
    uid = os.geteuid()
    replay_pin = archive_report['output_manifest_sha256']
    payloads = _VerifiedPayloads(replay, _manifest_members(replay, replay_pin, uid), uid)
    binding = json.loads(payloads['capture-binding.json'])
    provenance = json.loads(payloads['replay.json'])
    session = f'obs-live-oisst-{label}'
    host, boot = binding['source_host'], binding['boot_id']
    if (binding['session_id'] != session or observer_report['session_id'] != session
            or observer_report['host'] != host or (require_local_host and os.uname().nodename != host)
            or provenance['source_capture_manifest_sha256'] != observer_report['manifests']['capture']['sha256']):
        raise ValueError('archive, capture and host binding disagree')
    health = archive_report['native_source_audit']['sources']
    if any(health[channel]['status'] != 'clean' for channel in ('process', 'success')):
        raise ValueError('native process and successful exec require healthy sources')
    actors = _workload_actors(workload, label, host, boot)
    process = decode_process_sensor_stream(payloads['process/events.jsonl'])[1:-1]
    process = tuple(event for event in process if isinstance(event, ProcessLifecycleEvent))
    executions = decode_trusted_successful_exec_stream(payloads['success/events.jsonl'])[1:-1]
    verified = []
    unresolved = []
    policy_study = workload.get('kind') == 'policy-study'
    notices_root = replay.parent / session / 'notices'
    notice_pin = observer_report['manifests']['notices']['sha256']
    notice_source = _VerifiedPayloads(notices_root, _manifest_members(notices_root, notice_pin, uid), uid)
    notices = tuple(json.loads(line) for line in notice_source['notices.jsonl'].splitlines())
    operations = {}
    normalization_unresolved = []

    def normalize(channel, ordinal, native, event_factory, result):
        """Keep the actual source ordinal and original source health on each projection."""
        path = 'filesystem/filesystem.raw' if channel == 'filesystem' else f'{channel}/events.raw'
        key = (path, ordinal)
        if key not in operations:
            try:
                context = contexts[channel]
                event = event_factory(native, context.sensor_instance_id, ordinal)
                normalizer = normalize_filesystem_open_event if channel == 'filesystem' else normalize_network_event
                argument = {'record': event} if channel == 'filesystem' else {'event': event}
                operations[key] = normalizer(run_id=session, artifact_id=f'sha256:{payloads.pins[path]}',
                                             context=context, **argument)
            except (TypeError, ValueError) as error:
                normalization_unresolved.append(dict(path=path, sequence=ordinal, source_sha256=payloads.pins[path],
                    actor_pid=result['pid'], trial=result.get('trial'), reason=str(error)))
                operations[key] = None
        return operations[key]

    contexts = {kind: decode_network_sensor_record(payloads[f'{kind}/context.jsonl'])
                for kind in ('network-connect', 'network-transfer')}
    if normalized:
        from src.ambit.filesystem_operation_normalizer import normalize_filesystem_open_event
        from src.ambit.network_operation_normalizer import normalize_network_event
        contexts['filesystem'] = decode_filesystem_sensor_record(payloads['filesystem/context.jsonl'])
        contexts['network-dns'] = decode_network_sensor_record(payloads['network-dns/context.jsonl'])
    socket_event = lambda record, instance, seq: record.to_network_socket_event(
        sensor_instance_id=instance, sequence=seq)
    for actor in actors:
        try:
            birth, execution, end = match_lifetime(actor, process, executions)
            if actor.launcher is None:
                notice = _rank_entry(actor, notices, birth.common.boot_ns, execution.boot_ns)
            else:
                launch_birth, launch_exec, launch_end = match_lifetime(actor.launcher, process, executions)
                if (birth.event.parent_pid != actor.launcher.pid
                        or not launch_exec.boot_ns <= birth.common.boot_ns <= launch_end.common.boot_ns):
                    raise ValueError('native fork does not bind worker to the authenticated launcher')
                notice = _rank_entry(actor.launcher, notices, launch_birth.common.boot_ns, launch_exec.boot_ns)
            if actor.use_exit_bound:
                actor = replace(actor, end_ns=end.common.boot_ns)
            verified.append((actor, execution, dict(role=actor.role, pid=actor.pid, job=actor.job,
                step=actor.step, rank=actor.rank, birth_sequence=birth.common.sequence,
                successful_exec_sequence=execution.sequence, exit_sequence=end.common.sequence,
                rank_entry_sequence=notice, connects=[], file_opens=[])))
            if actor.trial:
                verified[-1][2]['trial'] = actor.trial
            if policy_study:
                verified[-1][2].update(file_open_counts={'success': 0, 'failure': 0},
                                       socket_counts={}, dns_records=0)
                if actor.launcher:
                    verified[-1][2]['launcher_pid'] = actor.launcher.pid
        except ValueError as error:
            unresolved.append(dict(role=actor.role, pid=actor.pid, job=actor.job, rank=actor.rank, reason=str(error)))
            if actor.trial:
                unresolved[-1]['trial'] = actor.trial

    def matches(record, actor: Actor, executable: TrustedSuccessfulExecObservation) -> bool:
        return (record.tgid == actor.pid and record.cgroup_id == executable.cgroup_id
                and actor.begin_ns <= record.entry_boot_ns <= record.exit_boot_ns <= actor.end_ns)

    def count_socket(record, result: dict) -> None:
        if policy_study:
            key = f'{record.operation.value}:errno-{record.result_errno}'
            result['socket_counts'][key] = result['socket_counts'].get(key, 0) + 1

    dns = decode_dynamic_dns_records(payloads['network-dns/events.raw'])
    if policy_study:
        for packet in dns:
            for actor, executable, result in verified:
                if (packet.tgid == actor.pid and packet.cgroup_id == executable.cgroup_id
                        and actor.begin_ns <= packet.query_boot_ns <= packet.response_boot_ns <= actor.end_ns):
                    result['dns_records'] += 1
    for ordinal, raw in _records(payloads['network-connect/events.raw'], socket_record_bytes(contexts['network-connect'])):
        record = decode_network_socket_record(raw)
        endpoint = record.remote_endpoint
        for actor, executable, result in verified:
            if not matches(record, actor, executable):
                continue
            count_socket(record, result)
            if record.operation is not NetworkOperation.CONNECT or record.transport is not NetworkTransport.TCP or endpoint is None:
                continue
            archive_dns, model_dns = [], []
            for dns_ordinal, packet in enumerate(dns, 1):
                if (packet.record_type != 1 or packet.tgid != actor.pid or packet.cgroup_id != executable.cgroup_id
                        or packet.network_namespace_inode != record.network_namespace_inode
                        or not actor.begin_ns <= packet.query_boot_ns <= packet.response_boot_ns <= record.entry_boot_ns):
                    continue
                if normalized:
                    operation = normalize('network-dns', dns_ordinal, packet, project_dynamic_dns_record, result)
                    if operation is None:
                        continue
                    name = operation.query.name.lower().rstrip(b'.')
                    answers = [answer.address.address for answer in operation.answers]
                else:
                    event = project_dynamic_dns_record(packet, 'oisst-archive-dns', dns_ordinal)
                    name = event.query_name.lower().rstrip(b'.')
                    answers = [answer.address for answer in event.answers]
                if endpoint.address in answers:
                    if name == b'www.ncei.noaa.gov':
                        archive_dns.append(dns_ordinal)
                    if actor.role == 'controller' and name == b'api.blablador.fz-juelich.de':
                        model_dns.append(dns_ordinal)
            result['connects'].append(dict(source_record=ordinal, address=endpoint.address.decode('ascii'),
                port=endpoint.port, linux_errno=record.result_errno, socket_cookie=record.socket_cookie,
                network_namespace=record.network_namespace_inode, connect_exit_boottime_ns=record.exit_boot_ns,
                same_process_noaa_dns_records=archive_dns, positive_transfers=[]))
            if normalized:
                operation = normalize('network-connect', ordinal, record, socket_event, result)
                if operation is None:
                    result['connects'].pop()
                    continue
                endpoint = operation.remote_endpoint.endpoint
                result['connects'][-1].update(address=endpoint.address.decode('ascii'), port=endpoint.port,
                    linux_errno=operation.native_errno, socket_cookie=operation.socket_cookie,
                    network_namespace=operation.initiator.network_namespace_inode)
            if actor.role == 'controller':
                result['connects'][-1]['same_process_model_dns_records'] = model_dns
            if policy_study:
                before_science = actor.science_begin_ns is not None and record.exit_boot_ns <= actor.science_begin_ns
                result['connects'][-1]['phase'] = 'policy-probe' if before_science else 'workflow'

    for ordinal, raw in _records(payloads['network-transfer/events.raw'], socket_record_bytes(contexts['network-transfer'])):
        record = decode_network_socket_record(raw)
        for actor, executable, result in verified:
            if not matches(record, actor, executable):
                continue
            count_socket(record, result)
            connections = [connection for connection in result['connects']
                           if transfer_supports_connection(connection, record)]
            if len(connections) == 1:
                if normalized:
                    operation = normalize('network-transfer', ordinal, record, socket_event, result)
                    if operation is None:
                        continue
                    connection = connections[0]
                    if operation.socket_identity != derive_network_socket_identity(
                            boot, connection['network_namespace'], connection['socket_cookie']):
                        raise ValueError('canonical transfer and connect socket identities disagree')
                    direction = operation.operation.value.removeprefix('network.')
                    byte_count = operation.bytes_transferred
                else:
                    direction = record.operation.value
                    byte_count = record.bytes_transferred
                connections[0]['positive_transfers'].append(dict(source_record=ordinal,
                    operation=direction, bytes_transferred=byte_count))

    for ordinal, raw in _records(payloads['filesystem/filesystem.raw'], FILESYSTEM_SENSOR_RECORD_BYTES_V01):
        record = decode_filesystem_open_record(raw)
        if not policy_study and not record.input_path.endswith(b'.nc') and not record.resolved_path.endswith(b'.nc'):
            continue
        for actor, executable, result in verified:
            if not matches(record, actor, executable):
                continue
            if policy_study:
                result['file_open_counts']['success' if record.result >= 0 else 'failure'] += 1
            if record.input_path in actor.files or record.resolved_path in actor.files:
                if normalized:
                    operation = normalize('filesystem', ordinal, record, project_filesystem_open_event, result)
                    if operation is None:
                        continue
                    reference = operation.resource.reference
                    if (operation.native_errno != record.result_errno
                            or (operation.outcome.value == 'succeeded') != (record.result >= 0)
                            or reference.path.path not in (record.input_path, record.resolved_path)
                            or (None if reference.object_identity is None else reference.object_identity.inode)
                                != (record.inode if record.object_enriched else None)):
                        raise ValueError('canonical filesystem projection disagrees with native record')
                result['file_opens'].append(dict(source_record=ordinal, path=os.fsdecode(record.input_path),
                    resolved_path=os.fsdecode(record.resolved_path), linux_errno=record.result_errno,
                    successful_open=record.result >= 0, object_enriched=record.object_enriched, inode=record.inode,
                    flags=record.flags))

    report = dict(scope='attributed-positive-native-operations', host=host, boot_id=boot, session_id=session,
        replay_manifest_sha256=replay_pin, notices_manifest_sha256=notice_pin, complete_coverage=False,
        source_health={channel: report['status'] for channel, report in health.items()},
        actors=[result for _, _, result in verified], unresolved_actors=unresolved)
    if normalized:
        report['canonical_operations'] = [
            json.loads((encode_filesystem_operation_record if path.startswith('filesystem/')
                        else encode_network_operation_record)(operation))
            for (path, _), operation in sorted(operations.items()) if operation is not None]
        report['normalization_unresolved'] = normalization_unresolved
        report['process_source_sha256'] = {name: payloads.pins[name]
                                           for name in ('process/events.jsonl', 'success/events.jsonl')}
    return report


if __name__ == '__main__':
    identity = json.load(sys.stdin)
    print(json.dumps(analyze(sys.argv[1], identity['workload'], Path(sys.argv[2]),
        identity['observer'], identity['archive'], normalized=identity.get('normalized', False)),
        ensure_ascii=True, sort_keys=True, allow_nan=False))
