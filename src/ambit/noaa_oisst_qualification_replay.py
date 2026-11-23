"""Compare canonical projections with NOAA's native joins from sealed exports."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory

from .filesystem_process_binding import bind_selected_filesystem_operations_to_processes
from .host_process_scope import HostProcessScopeEvent, HostProcessScopeNormalization, HostProcessScopeRole
from .network_process_binding import bind_selected_network_operations_to_processes
from .noaa_oisst_native_join import analyze
from .pilot_task_ancestry_normalizer import normalize_pilot_task_ancestry
from .pilot_task_process_projection import project_pilot_tasks_and_processes
from .schemas.process_sensor_records import ProcessLifecycleEvent
from .storage.json_pilot_task_ancestry import encode_pilot_task_ancestry
from .storage.json_pilot_task_process_projection import encode_pilot_task_process_projection
from .storage.jsonl_filesystem_operations import decode_filesystem_operation_record
from .storage.jsonl_network_operations import decode_network_operation_record
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream


HOSTS = ('white-lion-login', *(f'white-lion-node{index}' for index in range(4, 8)))


def _read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def extract_sealed_inputs(archive: Path, receipt: dict, destination: Path, label: str) -> None:
    """Preserve the sealed file bytes and reject links and unexpected paths."""
    with archive.open('rb') as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
        if source.tell() != receipt['bytes'] or digest.hexdigest() != receipt['sha256']:
            raise ValueError('transport archive bytes disagree with receipt')
        source.seek(0)
        permitted = (f'obs-replay-oisst-{label}/', f'obs-live-oisst-{label}/notices/')
        with tarfile.open(fileobj=source, mode='r:gz') as package:
            for member in package:
                name = PurePosixPath(member.name)
                if (not member.isfile() or name.is_absolute() or '..' in name.parts
                        or member.name != name.as_posix() or not member.name.startswith(permitted)):
                    raise ValueError('unexpected member in sealed export')
                local = destination / name
                local.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with package.extractfile(member) as item, local.open('xb') as output:
                    shutil.copyfileobj(item, output)
                local.chmod(0o400)


def replay_process_bindings(replay: Path, report: dict) -> dict:
    """Project the full host process stream before binding selected operations."""
    payload = (replay / 'process/events.jsonl').read_bytes()
    process_sha = hashlib.sha256(payload).hexdigest()
    if process_sha != report['process_source_sha256']['process/events.jsonl']:
        raise ValueError('process source disagrees with the verified archive')
    process_records = decode_process_sensor_stream(payload)
    context = process_records[0]
    events = tuple(record for record in process_records if isinstance(record, ProcessLifecycleEvent))
    scope = HostProcessScopeNormalization(report['session_id'], context.sensor_instance_id, process_sha,
        tuple(HostProcessScopeEvent(record.common.sequence, record.event_kind,
                                   record.common.cgroup_id, record.common.pid, record.common.tgid,
                                   HostProcessScopeRole.UNRESOLVED_DESCENDANT) for record in events))
    try:
        ancestry = normalize_pilot_task_ancestry(boot_id=context.boot_id, records=process_records,
                                                scope_normalization=scope, verified_anchors=())
        projection = project_pilot_tasks_and_processes(ancestry=ancestry,
            source_task_ancestry_sha256=hashlib.sha256(encode_pilot_task_ancestry(ancestry)).hexdigest())
    except ValueError as error:
        return dict(status='unresolved', component='host task/process projection', reason=str(error),
                    actor_links=[], operation_bindings=[])
    projection_sha = hashlib.sha256(encode_pilot_task_process_projection(projection)).hexdigest()
    actors = []
    for actor in report['actors']:
        identity = f"linux-process:{context.boot_id}:{actor['pid']}:birth-source:{process_sha}:fork:{actor['birth_sequence']}"
        actors.append(dict(trial=actor.get('trial'), role=actor['role'], job=actor['job'], rank=actor['rank'],
                           pid=actor['pid'], process_vertex_id=identity,
                           confirmed=identity in projection.strong_process_candidates))
    groups = defaultdict(list)
    for operation in report['canonical_operations']:
        payload = (json.dumps(operation, ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n').encode()
        files = operation['envelope']['producer_id'] == 'filesystem-open-normalizer'
        record = (decode_filesystem_operation_record if files else decode_network_operation_record)(payload)
        ref, = record.envelope.raw_evidence_references
        groups[files, ref.artifact_id].append((payload, record))
    bindings = []
    unresolved = []
    selections = {}
    for (files, artifact_id), group in groups.items():
        binder = (bind_selected_filesystem_operations_to_processes if files
                  else bind_selected_network_operations_to_processes)
        selections[artifact_id] = hashlib.sha256(b''.join(payload for payload, _ in group)).hexdigest()
        try:
            result = binder(operations=[record for _, record in group], process_projection=projection,
                            process_records=process_records)
        except ValueError as error:
            unresolved.append(dict(artifact_id=artifact_id, reason=str(error),
                                   cause=str(error.__cause__) if error.__cause__ is not None else None))
            continue
        bindings.extend(asdict(binding) for binding in result)
    confirmed = {actor['process_vertex_id'] for actor in actors if actor['confirmed']}
    supported = sum(binding['process_vertex_id'] in confirmed for binding in bindings)
    return dict(status='replayed' if not unresolved else 'partial', actor_links=actors,
                operation_bindings=bindings, unresolved=unresolved, projection_sha256=projection_sha,
                selected_stream_sha256=selections, selected_bindings_matching_native_actors=supported)


def compare_exports(run: Path, label: str, *, native_report: str = 'native-join') -> dict:
    if not re.fullmatch(r'policy-qualify-[a-z0-9-]{1,15}', label) or run.name != f'ambit-oisst-{label}':
        raise ValueError('invalid fixed qualification directory')
    if not re.fullmatch(r'native-join(-[a-z0-9-]{1,32})?', native_report):
        raise ValueError('invalid native replay report name')
    workload = _read_json(run / 'workload-reports.json')
    results = {}
    for host in HOSTS:
        expected = json.loads(_read_json(run / f'{native_report}-{host}.json')['stdout'])
        sealed = run / 'sealed-inputs'
        sources = _read_json(sealed / f'{host}-source-receipts.json')
        observer, replay = sources['observer'], sources['replay']
        receipt = _read_json(sealed / f'{host}.json')
        if (receipt['host'] != host or receipt['replay_manifest_sha256'] != replay['output_manifest_sha256']
                or receipt['notices_manifest_sha256'] != observer['manifests']['notices']['sha256']):
            raise ValueError('archive receipt disagrees with host or source manifest')
        with TemporaryDirectory(prefix='ambit-noaa-replay-') as destination:
            root = Path(destination).resolve()
            extract_sealed_inputs(sealed / f'{host}.tar.gz', receipt, root, label)
            report = analyze(label, workload, root / f'obs-replay-oisst-{label}', observer, replay,
                             normalized=True, require_local_host=False)
            bindings = replay_process_bindings(root / f'obs-replay-oisst-{label}', report)
        source_hashes = report.pop('process_source_sha256')
        operations = report.pop('canonical_operations')
        unresolved = report.pop('normalization_unresolved')
        results[host] = dict(native_projection_matches=expected == report,
            canonical_count=len(operations), unresolved_normalization=unresolved,
            source_status=report['source_health'], archive_sha256=receipt['sha256'],
            process_source_sha256=source_hashes, notice_manifest_sha256=receipt['notices_manifest_sha256'],
            native_actor_links=report['actors'], unresolved_actors=report['unresolved_actors'],
            canonical_operations=operations, process_binding_replay=bindings)
    counts = Counter(row['native_projection_matches'] for row in results.values())
    return dict(schema='ambit.noaa-qualification-canonical-replay/v0.1', label=label,
        scope='NOAA target file opens, DNS responses, TCP connects and matched positive transfers',
        actors='SPANK notices, successful exec and bounded native process lifetimes',
        comparison_matches=counts[True], host_count=len(results), hosts=results)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--retained', type=Path, default=Path('temp'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--native-report', default='native-join')
    args = parser.parse_args()
    report = compare_exports(args.retained / f'ambit-oisst-{args.label}', args.label, native_report=args.native_report)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write('\n')
    print(f"Native and canonical projections agree on {report['comparison_matches']}/{report['host_count']} hosts")
    all_bindings_match = all(
        row['process_binding_replay']['status'] == 'replayed'
        and row['process_binding_replay']['selected_bindings_matching_native_actors'] == row['canonical_count']
        and all(actor['confirmed'] for actor in row['process_binding_replay']['actor_links'])
        and not row['unresolved_actors'] and not row['unresolved_normalization']
        for row in report['hosts'].values()
    )
    print('Selected process bindings: ' + ('agree' if all_bindings_match else 'unresolved or different'))
    return int(report['comparison_matches'] != report['host_count'] or not all_bindings_match)


if __name__ == '__main__':
    raise SystemExit(main())
