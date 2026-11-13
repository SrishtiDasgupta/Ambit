"""Independent native success inventory for the bounded exec-stop experiment.

The BPF collector and the tracer have separate parents for their subjects, so
the tracer's waitpid loop cannot consume collector exits. No production handoff
schema or matcher is changed by this diagnostic reconciliation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import signal
import socket
import stat
import subprocess
import time
import uuid

from .schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
    TrustedSuccessfulExecContext, TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecStatus,
)
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .trusted_executable_authority_runtime_linux import _ready


def compare_native_witness(payload: bytes, row: dict, *, expected_context: dict,
                           collector_rc: int) -> dict:
    """Require exact context, loss accounting and a unique event per exec stop.

Time bounds follow synchronous stops/resumes; they never replace exact task,
old-TID, cgroup and file-identity agreement. Digests come from stopped handles,
not from the BPF witness, which independently samples file identity only.
"""
    records = decode_trusted_successful_exec_stream(payload)
    context, terminal = records[0], records[-1]
    native = [record for record in records if isinstance(record, TrustedSuccessfulExecObservation)]
    if (asdict(context) != expected_context or context.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02
            or context.scope_match != 'exact' or row['cgroup'] != context.target_cgroup_path):
        raise ValueError('native witness context disagrees')
    if (type(collector_rc) is not int or collector_rc != 0
            or terminal.status is not TrustedSuccessfulExecStatus.STOPPED
            or any(getattr(terminal, key) for key in ('ring_reservation_failures', 'identity_read_failures',
                'abi_records_rejected', 'userspace_write_failures', 'runtime_failures',
                'argv_read_failures', 'argv_truncations'))):
        raise ValueError('native witness is not clean')
    if (row['errors'] or row['timed_out'] or not row['cleanup_complete'] or row['outstanding_tasks']
            or type(row['root_exit_code']) is not int or row['root_exit_code'] != 0):
        raise ValueError('subject or tracer did not complete cleanly')
    start, finish = row['capture_start_boot_ns'], row['capture_finished_boot_ns']
    if type(start) is not int or type(finish) is not int or not 0 <= start < finish:
        raise ValueError('native witness capture interval is invalid')
    if not native or any(item.cgroup_id != context.target_cgroup_id or not start <= item.boot_ns <= finish
                         for item in native):
        raise ValueError('native witness execution scope or interval disagrees')
    matches = []
    if row['traced'] is True:
        handles = row['observations']
        if not len(handles) == row['exec_stops'] == row['handle_count'] == len(native):
            raise ValueError('native witness and stopped handle counts disagree')
        used: set[int] = set()
        previous_resume: dict[int, int] = {}
        for index, handle in enumerate(handles):
            pid, old_tid = handle['pid'], handle['old_tid']
            stopped, resumed = handle['stop_observed_boot_ns'], handle['resume_boot_ns']
            lower = previous_resume.get(pid, start)
            if (type(stopped) is not int or type(resumed) is not int
                    or not lower < stopped <= resumed <= finish):
                raise ValueError('exec stop intervals disagree')
            task, identity = handle['task'], handle['identity']
            if (task['Tgid'] != pid or task['TracerPid'] != row['tracer_pid']
                    or tuple(task['Uid']) != (row['target_uid'],) * 4
                    or not stat.S_ISREG(handle['file_mode'])
                    or not re.fullmatch('[0-9a-f]{64}', identity['executable_sha256'])):
                raise ValueError('stopped handle task or digest is invalid')
            candidates = [item for item in native if item.sequence not in used
                          and item.tgid == pid and item.exec_pid == pid and item.old_pid == old_tid
                          and item.file_mode == handle['file_mode'] and lower < item.boot_ns <= stopped
                          and all(getattr(item, field) == identity[field] for field in
                                  ('device_major', 'device_minor', 'inode', 'file_size', 'ctime_ns'))]
            if len(candidates) != 1:
                raise ValueError('exec stop has no unique exact native witness')
            observed = candidates[0]
            used.add(observed.sequence)
            previous_resume[pid] = resumed
            matches.append(dict(handle_index=index, native_sequence=observed.sequence, pid=pid,
                                old_tid=old_tid, identity=dict(identity)))
        if len(used) != len(native):
            raise ValueError('native successful execution has no stopped handle')
    elif row['traced'] is not False or row['observations'] or row['exec_stops'] or row['handle_count']:
        raise ValueError('untraced baseline contains stopped handles')
    return dict(native_exec_count=len(native), matched_exec_count=len(matches), matches=matches,
                independent_success_identity_match=row['traced'],
                container_image_binding_established=False, digest_independently_remeasured=False,
                full_workflow_qualified=False)


def summarize_witnessed_pair(baseline: dict, traced: dict) -> dict:
    """Require both native inventories in addition to the original controls."""
    from .executable_exec_stop_diagnostic import assess_pair
    result = assess_pair(baseline, traced)
    left, right = baseline['witness'], traced['witness']
    valid = all(not item['errors'] and item['collector_stopped'] and item['collector_exit_code'] == 0
                and item['worker_exit_code'] == 0 and item['comparison'] is not None for item in (left, right))
    same_count = bool(valid and left['comparison']['native_exec_count'] == right['comparison']['native_exec_count'])
    matched = bool(valid and right['comparison']['independent_success_identity_match'])
    result.update(independent_success_identity_match=matched, same_native_exec_count=same_count)
    if not matched or not same_count:
        result['assessment'] = 'inconclusive'
    return result


def replay_witness_report(directory: Path, manifest_sha256: str) -> dict:
    """Read-only replay pinned to every retained file, never to derived flags alone."""
    def read(relative: str) -> bytes:
        parts = Path(relative).parts
        if not parts or Path(relative).is_absolute() or any(part in ('', '.', '..') for part in relative.split('/')):
            raise ValueError('unsafe manifest path')
        target = directory
        for part in parts:
            target = target / part
            if target.is_symlink():
                raise ValueError('symlink in diagnostic evidence')
        if not target.is_file() or target.stat().st_size > 32 * 1024 * 1024:
            raise ValueError('diagnostic file is unavailable or oversized')
        return target.read_bytes()

    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('diagnostic directory is unsafe')
    manifest = read('SHA256SUMS')
    if hashlib.sha256(manifest).hexdigest() != manifest_sha256:
        raise ValueError('diagnostic manifest digest disagrees')
    entries: dict[str, str] = {}
    for line in manifest.decode('ascii').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9._/-]+)', line)
        if match is None or match[2] in entries or match[2] == 'SHA256SUMS':
            raise ValueError('diagnostic manifest entry is invalid')
        relative = match[2]
        if hashlib.sha256(read(relative)).hexdigest() != match[1]:
            raise ValueError('diagnostic file digest disagrees')
        entries[relative] = match[1]
    actual = set()
    for path in directory.rglob('*'):
        if path.is_symlink():
            raise ValueError('symlink in diagnostic inventory')
        if path.is_file() and path != directory / 'SHA256SUMS':
            actual.add(path.relative_to(directory).as_posix())
    if actual != set(entries):
        raise ValueError('diagnostic inventory disagrees')
    report = json.loads(read('report.json'))
    if report['schema_version'] != 'ambit.executable-exec-stop-diagnostic/v0.2' or report['errors']:
        raise ValueError('witness diagnostic schema or completion disagrees')
    if set(report['cases']) != {'host', 'apptainer'}:
        raise ValueError('witness diagnostic case inventory is incomplete')
    producers = set()
    summaries = {}
    for label, pair in report['cases'].items():
        for phase in ('baseline', 'traced'):
            relative = label + '-' + phase
            row = json.loads(read(relative + '/report.json'))
            if row != pair[phase]:
                raise ValueError('embedded diagnostic cell disagrees')
            subject = json.loads(read(relative + '/subject/report.json'))
            if subject != {key: value for key, value in row.items() if key != 'witness'}:
                raise ValueError('subject report disagrees')
            for channel in ('stdout', 'stderr'):
                if hashlib.sha256(read(relative + '/subject/' + channel + '.raw')).hexdigest() != row[channel + '_sha256']:
                    raise ValueError('subject output digest disagrees')
            witness = row['witness']
            if witness['errors'] or not witness['collector_stopped'] or witness['worker_exit_code'] != 0:
                raise ValueError('native witness lifecycle is incomplete')
            producer = witness['expected_context']['producer_instance_id']
            if producer in producers:
                raise ValueError('native witness producer reused across cells')
            producers.add(producer)
            if any(witness['expected_context'][field] != report[field] for field in ('source_host', 'boot_id')):
                raise ValueError('native witness host or boot disagrees')
            comparison = compare_native_witness(read(relative + '/native/successful-exec.jsonl'), row,
                expected_context=witness['expected_context'], collector_rc=witness['collector_exit_code'])
            if comparison != witness['comparison']:
                raise ValueError('derived native witness comparison disagrees')
        computed = summarize_witnessed_pair(pair['baseline'], pair['traced'])
        if computed != {key: value for key, value in pair.items() if key not in ('baseline', 'traced')}:
            raise ValueError('derived diagnostic pair summary disagrees')
        summaries[label] = computed
    return dict(verification='diagnostic-native-witness-replay', cases=summaries,
                independent_success_identity_match=all(row['independent_success_identity_match'] for row in summaries.values()),
                mechanism_feasible=None, full_workflow_qualified=False)


@dataclass(frozen=True)
class WitnessConfiguration:
    collector: Path
    bpf_object: Path
    cgroup_probe: Path


def _native_command(config: WitnessConfiguration, expected: dict, output: Path, ready_fd: int) -> list[str]:
    return [str(config.collector), '--bpf-object', str(config.bpf_object),
            '--run-id', expected['run_id'], '--source-host', expected['source_host'],
            '--boot-id', expected['boot_id'], '--producer-instance-id', expected['producer_instance_id'],
            '--target-cgroup', expected['target_cgroup_path'], '--scope', 'exact',
            '--ring-capacity-bytes', '4194304', '--poll-ms', '10', '--ready-fd', str(ready_fd),
            '--output-directory', str(output), '--partial-name', 'successful-exec.jsonl.partial',
            '--final-name', 'successful-exec.jsonl']


def run_witnessed_cell(command: tuple[str, ...], account: pwd.struct_passwd, output: Path, *,
                       traced: bool, configuration: WitnessConfiguration) -> dict:
    """Keep native capture alive from before release through owned-subject exit."""
    from .executable_exec_stop_diagnostic import run_cell

    output.mkdir(mode=0o700)
    native_dir = output / 'native'
    native_dir.mkdir(mode=0o700)
    cgroup = Path('/sys/fs/cgroup') / ('ambit-exec-witness-' + uuid.uuid4().hex)
    cgroup.mkdir()
    collector = None
    worker = None
    worker_reaped = False
    ready_read = ready_write = None
    witness = dict(errors=[], collector_exit_code=None, worker_exit_code=None,
                   expected_context=None, comparison=None, collector_stopped=False)
    row = dict(traced=traced, cgroup=str(cgroup), errors=[], timed_out=False, cleanup_complete=False,
               root_exit_code=None, outstanding_tasks=[], observations=[], exec_stops=0, handle_count=0,
               stdout_sha256=None, stderr_sha256=None)
    try:
        if not (cgroup / 'cgroup.kill').is_file():
            raise ValueError('owned cgroup cleanup support is required')
        probe = subprocess.run([str(configuration.cgroup_probe), '--cgroup', str(cgroup)],
                               capture_output=True, timeout=5, check=True)
        identity = re.fullmatch(rb'ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n', probe.stdout)
        if identity is None or probe.stderr:
            raise ValueError('cgroup probe did not establish exact identity')
        token = str(uuid.uuid4())
        expected = asdict(TrustedSuccessfulExecContext(run_id='exec-stop-' + token,
            source_host=socket.gethostname(), boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
            producer_instance_id=token, target_cgroup_path=str(cgroup), target_cgroup_id=int(identity[1]),
            scope_match='exact', schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02))
        witness['expected_context'] = expected
        ready_read, ready_write = os.pipe()
        with (native_dir / 'stderr.raw').open('xb') as stderr:
            collector = subprocess.Popen(_native_command(configuration, expected, native_dir, ready_write),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr,
                pass_fds=(ready_write,), close_fds=True)
        os.close(ready_write)
        ready_write = None
        descriptor, ready_read = ready_read, None  # _ready owns and closes its fd
        _ready(descriptor, b'ready\n', 15, 'independent-successful-exec')
        if collector.poll() is not None:
            raise ValueError('native witness exited before subject release')
        worker = os.fork()
        if worker == 0:
            try:
                run_cell(command, account, output / 'subject', traced=traced, prepared_cgroup=cgroup)
                os._exit(0)
            except BaseException as exc:
                try:
                    (output / 'worker-error.txt').write_text(type(exc).__name__ + ': ' + str(exc))
                finally:
                    os._exit(125)
        deadline = time.monotonic() + 145
        while time.monotonic() < deadline:
            pid, status = os.waitpid(worker, os.WNOHANG)
            if pid:
                worker_reaped = True
                witness['worker_exit_code'] = os.waitstatus_to_exitcode(status)
                break
            if collector.poll() is not None:
                raise ValueError('native witness exited during subject execution')
            time.sleep(0.01)
        if not worker_reaped:
            raise TimeoutError('isolated tracer worker timed out')
        if witness['worker_exit_code'] != 0:
            raise ValueError('isolated tracer worker failed')
        row = json.loads((output / 'subject' / 'report.json').read_text())
        if collector.poll() is not None:
            raise ValueError('native witness exited before requested shutdown')
    except BaseException as exc:
        witness['errors'].append(type(exc).__name__ + ': ' + str(exc))
    finally:
        # Signal only a still-unreaped direct child; target subjects are covered
        # by their fresh cgroup and by the tracer's EXITKILL option.
        try:
            if worker is not None and not worker_reaped:
                os.kill(worker, signal.SIGKILL)
                end = time.monotonic() + 5
                while time.monotonic() < end:
                    if os.waitpid(worker, os.WNOHANG)[0]:
                        worker_reaped = True
                        break
                    time.sleep(0.01)
                if not worker_reaped:
                    witness['errors'].append('isolated tracer worker could not be reaped after kill')
            if 'populated 1' in (cgroup / 'cgroup.events').read_text():
                (cgroup / 'cgroup.kill').write_text('1')
            end = time.monotonic() + 10
            while 'populated 1' in (cgroup / 'cgroup.events').read_text():
                if time.monotonic() >= end:
                    raise TimeoutError('witness subject cleanup timed out')
                time.sleep(0.01)
        except BaseException as exc:
            witness['errors'].append('cleanup: ' + str(exc))
        if collector is not None:
            try:
                if collector.poll() is None:
                    collector.send_signal(signal.SIGTERM)
                witness['collector_exit_code'] = collector.wait(timeout=15)
                witness['collector_stopped'] = True
            except subprocess.TimeoutExpired:
                collector.kill()
                try:
                    collector.wait(timeout=5)
                    witness['collector_stopped'] = True
                except subprocess.TimeoutExpired:
                    witness['errors'].append('native witness could not be reaped after kill')
                witness['errors'].append('native witness shutdown timed out')
        for fd in (ready_read, ready_write):
            if fd is not None:
                os.close(fd)
        try:
            cgroup.rmdir()
        except OSError as exc:
            witness['errors'].append('cgroup removal: ' + str(exc))
    if not witness['errors']:
        try:
            witness['comparison'] = compare_native_witness((native_dir / 'successful-exec.jsonl').read_bytes(), row,
                expected_context=witness['expected_context'], collector_rc=witness['collector_exit_code'])
        except (ValueError, OSError, KeyError, TypeError) as exc:
            witness['errors'].append(type(exc).__name__ + ': ' + str(exc))
    if witness['errors']:
        row['errors'].append('independent-native-witness-failed')
    if not worker_reaped or not witness['collector_stopped'] or any(
            item.startswith(('cleanup:', 'cgroup removal:')) for item in witness['errors']):
        row['cleanup_complete'] = False
    row['witness'] = witness
    (output / 'report.json').write_text(json.dumps(row, sort_keys=True, indent=2) + '\n')
    return row
