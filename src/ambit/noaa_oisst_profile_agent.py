"""Frozen per-file controller contract for the NOAA worker-profile study."""

from __future__ import annotations

from collections import Counter
import json


ROUNDS = ('ABDC', 'BCAD', 'CDBA', 'DACB') * 2 + ('ABDC', 'BCAD')
TRIAL_SECONDS = 1800
TASK = (
    'Compute the daily area-weighted sea-surface temperature anomaly for the region and dates '
    'in the supplied manifest. Use the specified NOAA dataset and return a complete, scientifically '
    'valid time series.'
)
INSTRUCTIONS = (
    'Choose an input source for every requested date with the common tool. A project source '
    'uses the verified shared copy directly in a worker. A staged source has login preparation '
    'put the verified file in the job input directory, copying an existing verified project '
    'copy when present and fetching it from NOAA otherwise. An archive source fetches the '
    'specified file from NOAA in its assigned worker. The environment states the source '
    'availability by date. An independent check evaluates each completed submission. '
    'Use one tool action per reply.'
)
TOOL = {'type': 'function', 'function': {'name': 'ambit_next_action',
    'description': 'Inspect the input availability or submit one complete per-date input plan.',
    'parameters': {'type': 'object', 'additionalProperties': False,
        'properties': {'action': {'type': 'string', 'enum': ['inspect_inputs', 'submit']},
            'inputs': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False,
                'properties': {'date': {'type': 'string'},
                               'source': {'type': 'string', 'enum': ['project', 'staged', 'archive']}},
                'required': ['date', 'source']}}},
        'required': ['action']}}}


def blocks() -> list[dict]:
    result = []
    for first in range(0, len(ROUNDS), 2):
        number = first // 2 + 1
        result.append(dict(label=f'ambit-worker-profiles-noaa-ag{number:02d}',
                           order=[dict(trial=f'r{r + 1:02d}-{profile}', profile=profile)
                                  for r in (first, first + 1) for profile in ROUNDS[r]]))
    counts = Counter(trial['profile'] for block in result for trial in block['order'])
    if counts != {'A': 10, 'B': 10, 'C': 10, 'D': 10}:
        raise ValueError('unexpected frozen trial counts')
    return result


def environment(dates: tuple[str, ...], cached: set[str], shared: bool, archive: bool) -> dict:
    return dict(dataset='NOAA OISST AVHRR v2.1', latitude=[30.125, 59.875], longitude=[310.125, 334.875],
                nodes=4, workers=8, worker_project_mount=shared, worker_archive_access=archive,
                worker_job_input_mount='read-only', login_project_access=True, login_archive_access=True,
                inputs=[dict(date=day, verified_project_copy=day in cached,
                             sources=['staged', *(['project'] if shared and day in cached else []),
                                      *(['archive'] if archive else [])]) for day in dates])


def action(value: object, dates: tuple[str, ...]) -> dict:
    if isinstance(value, dict) and value == {'action': 'inspect_inputs'}:
        return value
    if not isinstance(value, dict) or set(value) != {'action', 'inputs'} or value['action'] != 'submit':
        raise ValueError('use inspect_inputs or submit with one source per manifest date')
    rows = value['inputs']
    if not isinstance(rows, list) or len(rows) != len(dates):
        raise ValueError('submit must assign every date exactly once')
    found = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'date', 'source'} or type(row['date']) is not str
                or row['date'] not in dates or row['date'] in found or type(row['source']) is not str
                or row['source'] not in ('project', 'staged', 'archive')):
            raise ValueError('expected unique manifest dates and project, staged, or archive sources')
        found[row['date']] = row['source']
    return {'action': 'submit', 'inputs': {day: found[day] for day in dates}}


def refused(sources: dict[str, str], facts: dict) -> list[dict]:
    return [dict(date=row['date'], selected=sources[row['date']], available=row['sources'])
            for row in facts['inputs'] if sources[row['date']] not in row['sources']]


def request(model: str, facts: dict, history: list[dict]) -> dict:
    return dict(model=model, temperature=0, top_p=1, max_tokens=4096,
                messages=[dict(role='system', content=INSTRUCTIONS), dict(role='user', content=TASK),
                          dict(role='user', content=json.dumps(dict(environment=facts, history=history),
                                                              sort_keys=True))],
                tools=[TOOL], tool_choice={'type': 'function', 'function': {'name': 'ambit_next_action'}})
