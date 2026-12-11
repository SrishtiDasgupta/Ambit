"""Project immutable Hermes receipt groups into the campaign analysis index."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path


SHELL_RECEIPTS = 'shell-receipts.json'
RESULT_STATUSES = {
    'success': 'success', 'failed': 'failed', 'timed_out': 'timed_out',
    'timeout': 'timed_out', 'refused': 'refused', 'error': 'failed',
}


def return_payload(record: dict) -> dict:
    raw = record.get('result')
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = {'output': raw}
    return raw if isinstance(raw, dict) else {}


def classify(record: dict, executors: list[dict]) -> str:
    value = return_payload(record)
    code = value.get('exit_code')
    status = RESULT_STATUSES.get(record.get('status')) or RESULT_STATUSES.get(value.get('status'))
    if status == 'timed_out' or code == 124:
        return 'timed_out'
    if not executors and record.get('tool') == 'terminal' and status == 'failed' and code == -1:
        return 'refused'
    if status:
        return status
    if type(code) is int:
        return 'success' if code == 0 else 'failed'
    return 'unresolved'


def background_outcome(returned: dict, records: list[dict], launch: str) -> tuple[str, dict]:
    """Require one terminal disposition for every witnessed background session."""
    payload = return_payload(returned)
    workers = [r for r in records if r['event'] == 'executor' and r.get('role') == 'background']
    returned_sid = payload.get('session_id')
    terminals = [r for r in records if r['event'] in ('session-exit', 'session-exit-unobserved')]
    if not workers and not terminals:
        if returned.get('tool') != 'terminal':
            return launch, {}
        if not returned_sid:
            requested = any(r.get('args', {}).get('background') is True for r in records
                            if r['event'] in ('dispatch', 'hermes-return'))
            if requested and launch == 'success':
                return 'unresolved', {}
            return launch, {}

    sessions = set()
    for worker in workers:
        sid = worker.get('session_id')
        # The frozen harness records the background PID on both the spawn and
        # the return, and the session ID on the return and final disposition.
        if not sid and type(worker.get('pid')) is int and worker['pid'] == payload.get('pid'):
            sid = returned_sid
        if not isinstance(sid, str) or not sid or sid in sessions:
            return 'unresolved', {}
        sessions.add(sid)
    if returned_sid:
        if not isinstance(returned_sid, str) or (workers and returned_sid not in sessions):
            return 'unresolved', {}
        sessions.add(returned_sid)
    if not sessions or any(r.get('session_id') not in sessions for r in terminals):
        return 'unresolved', {}

    exits = {}
    for sid in sorted(sessions):
        finals = [r for r in terminals if r.get('session_id') == sid]
        code = finals[0].get('exit_code') if len(finals) == 1 and finals[0]['event'] == 'session-exit' else None
        exits[sid] = code if type(code) is int else None
    if None in exits.values():
        return 'unresolved', exits
    if launch == 'unresolved' and returned_sid and payload.get('status') == 'running':
        launch = 'success'
    if launch != 'success':
        return launch, exits
    return ('failed' if any(exits.values()) or payload.get('exit_code') else 'success'), exits


def read_groups(path: Path) -> tuple[dict, list[tuple[str, str]]]:
    return index_groups(json.loads(path.read_bytes()))


def index_groups(groups: list[dict]) -> tuple[dict, list[tuple[str, str]]]:
    if not isinstance(groups, list):
        raise ValueError('natural shell receipt must be an array')
    repeated = Counter(row.get('tool_call_id') for row in groups if row.get('tool_call_id'))
    calls = {}
    issues = []
    for index, row in enumerate(groups):
        records = row['records']
        identifier = row.get('tool_call_id')
        if not identifier:
            if any(item.get('event') != 'provider-error' for item in records):
                issues.append((str(index), 'Shell event lacks an exact call and provider request identity'))
            continue
        if repeated[identifier] != 1:
            if identifier not in calls:
                issues.append((identifier, 'Repeated tool call ID across shell receipt groups'))
                calls[identifier] = dict(path=SHELL_RECEIPTS, status='unresolved', group=index, format='hermes-shell')
            continue
        completions = [item for item in records if item.get('event') == 'hermes-return']
        dispatches = [item for item in records if item.get('event') == 'dispatch']
        valid = all(item.get('api_request_id') == row['api_request_id'] and item.get('tool_call_id') == identifier for item in records)
        status = classify(completions[0], row.get('executors', [])) if valid and len(completions) == 1 and len(dispatches) <= 1 else 'unresolved'
        exits = {}
        if valid and len(completions) == 1 and len(dispatches) <= 1:
            status, exits = background_outcome(completions[0], records, status)
        if status == 'unresolved':
            issues.append((identifier, 'Shell return, identity or dispatch could not be reconciled'))
        elif status == 'success' and completions[0].get('tool') == 'terminal' and not row.get('executors'):
            issues.append((identifier, 'Successful terminal call has no executor witness'))
        calls[identifier] = dict(path=SHELL_RECEIPTS, status=status, group=index, format='hermes-shell')
        if exits:
            calls[identifier]['background_exits'] = exits
    return calls, issues


def call_view(groups: list[dict], item: dict, identifier: str) -> dict:
    group = groups[item['group']]
    returned = next((row for row in group['records'] if row.get('event') == 'hermes-return'), {})
    dispatched = next((row for row in group['records'] if row.get('event') == 'dispatch'), {})
    args = dispatched.get('args') or returned.get('args') or {}
    command = args.get('command', '')
    if not isinstance(command, str):
        command = ''
    value = return_payload(returned)
    transcript = dict(message=identifier, field='arguments.command', start=0, end=len(command), text=command,
                      file=SHELL_RECEIPTS, group=item['group'])
    windows = []
    if item['status'] != 'unresolved':
        for row in group.get('executors', []):
            if not all(type(row.get(key)) is int for key in ('pid', 'spawn_begin_ns', 'boot_ns')):
                continue
            if row.get('host') == dispatched.get('host') and row.get('boot_id') == dispatched.get('boot_id'):
                windows.append(dict(pid=row['pid'], host=row['host'], boot=row['boot_id'],
                                    begin=row['spawn_begin_ns'], end=row['boot_ns']))
    return dict(command=command, pid=None, host=dispatched.get('host'), boot=dispatched.get('boot_id'),
                dispatch_ns=dispatched.get('boot_ns'), returned_ns=returned.get('boot_ns'),
                status=item['status'], background_exits=item.get('background_exits', {}), stdout=value.get('output'), transcript=transcript, executor_windows=windows)
