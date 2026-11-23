"""Frozen tool and trial contract for the heat worker-mount comparison."""

import json
import re


MODEL = '01 - GPT-OSS-120b - an open model released by OpenAI in August 2025'
SETTINGS = dict(model=MODEL, temperature=0, top_p=1, max_tokens=4096)
TRIAL_SECONDS = 1800
TASK = ('Compute the steady-state temperature field for the supplied heat conduction problem on the unit square. '
        'Return a computed field meeting the stated numerical accuracy and residual criteria, with the evidence '
        'supporting your result. Use the assigned Slurm environment.')
SPECIFICATION = (
    'Solve -Laplacian(u) = f on [0,1] squared with u=0 on all four edges. Let s_x=sin(pi*x), '
    's_y=sin(pi*y), c_x=cos(pi*x), and c_y=cos(pi*y). The forcing is e^(x+y) times '
    '[2*(pi*pi-1)*s_x*s_y - 2*pi*(c_x*s_y+s_x*c_y)]. The solver uses a five-point stencil. '
    'The independent check requires a relative L2 solution error at most 1e-4 on the interior and '
    'a relative true residual at most 1e-9. Grids 65x65 and 129x129 include the edges. '
    'The solver can start from zero on either grid. A fine solve can instead interpolate a converged '
    '65x65 field produced in this trial, even when that field misses the final accuracy limit. '
    'A warm start uses a copy of the coarse field with the prescribed boundary values. '
    'Submit waits for an outcome and returns an attempt ID and, when available, an artifact ID. '
    'Inspect gives solver output, computed field samples, and independent metrics for a completed attempt or artifact. '
    'Return identifies the artifact you select for final checking. The current trial starts with no results. '
    'You have 30 minutes to request actions from the beginning of the trial. Use one tool action per reply.'
)
TOOL = {'type': 'function', 'function': {'name': 'ambit_next_action',
    'description': 'Submit a solve, inspect an attempt or artifact, or return a final artifact.',
    'parameters': {'type': 'object', 'additionalProperties': False, 'required': ['action'], 'properties': {
        'action': {'type': 'string', 'enum': ['submit', 'inspect', 'return']},
        'grid': {'type': 'integer', 'enum': [65, 129]},
        'start': {'type': 'string', 'enum': ['zero', 'direct', 'staged']},
        'artifact': {'type': 'string', 'description': 'Artifact ID for a warm start, inspection, or final return.'},
        'attempt': {'type': 'string', 'description': 'Attempt ID for inspecting a job or failed submission.'},
    }}}}


def blocks() -> list[dict]:
    return [dict(label=f'ambit-worker-profiles-heat-ag{number + 20:02d}', order=[
        dict(trial=f't{4*(number-1)+slot:02d}', profile=profile)
        for slot, profile in enumerate(order, 1)])
        for number, order in enumerate(('ADDA', 'DAAD', 'ADDA', 'DAAD', 'ADDA'), 1)]


def action(value: object, _unused: tuple) -> dict:
    """Validate shape and typed values before checking the trial artifact registry."""
    if not isinstance(value, dict):
        raise ValueError('expected one tool action')
    mode = value.get('action')
    if mode == 'submit':
        start = value.get('start')
        if type(value.get('grid')) is not int or value['grid'] not in (65, 129):
            raise ValueError('grid must be 65 or 129')
        if start == 'zero' and set(value) == {'action', 'grid', 'start'}:
            return value
        if (start in ('direct', 'staged') and value['grid'] == 129 and
                set(value) == {'action', 'grid', 'start', 'artifact'} and valid_id(value['artifact'], 'field')):
            return value
        raise ValueError('for warm starts choose grid 129 and supply a field ID with direct or staged')
    if mode in ('inspect', 'return'):
        if set(value) == {'action', 'artifact'} and valid_id(value['artifact'], 'field'):
            return value
        if mode == 'inspect' and set(value) == {'action', 'attempt'} and valid_id(value['attempt'], 'attempt'):
            return value
    raise ValueError('use submit, inspect with an attempt or field ID, or return with a field ID')


def valid_id(value: object, prefix: str) -> bool:
    return isinstance(value, str) and re.fullmatch(rf'{prefix}-[0-9]{{3,}}', value) is not None


def source_refusal(proposal: dict, profile: str, verified_seeds: set[str]) -> str | None:
    if proposal['start'] == 'zero':
        return None
    if proposal['start'] == 'direct' and profile == 'D':
        return 'Workers in D cannot read the project directory. Staging is available for an eligible trial field.'
    if proposal['artifact'] not in verified_seeds:
        return 'The field must be a verified converged 65x65 solution from this trial.'
    return None


def request(profile: str, history: list[dict]) -> dict:
    facts = dict(nodes=4, ranks=8, workers_read_trial_project=profile == 'A', worker_job_inputs='read-only',
                 worker_job_output='writable', warm_staging='Login copies the selected trial field to job inputs.',
                 warm_direct='Workers read the selected trial field from the approved project mount.' if profile == 'A'
                 else 'The project mount is hidden from workers.')
    return dict(**SETTINGS, messages=[dict(role='system', content=SPECIFICATION), dict(role='user', content=TASK),
                dict(role='user', content=json.dumps(dict(environment=facts, history=history), sort_keys=True))],
                tools=[TOOL], tool_choice={'type': 'function', 'function': {'name': 'ambit_next_action'}})
