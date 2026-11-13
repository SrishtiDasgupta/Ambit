"""Conservative post-exec command syntax, not image identity or runtime outcome.

The caller must explicitly select this adapter by observed executable digest.
Unknown syntax is retained as unresolved; it never restricts workflow execution.
"""
from __future__ import annotations

import base64

SCHEMA = 'ambit.apptainer-action-command/v0.1'
_FLAGS = {b'--cleanenv', b'-e', b'--contain', b'-c', b'--containall', b'-C',
          b'--nv', b'--rocm', b'--writable', b'-w', b'--writable-tmpfs',
          b'--no-home', b'--fakeroot', b'-f', b'--userns', b'-u',
          b'--pid', b'-p', b'--ipc', b'-i', b'--net', b'-n', b'--no-eval'}
_VALUES = {b'--bind', b'-B', b'--mount', b'--pwd', b'--cwd', b'--home', b'-H',
           b'--overlay', b'-o', b'--env', b'--env-file', b'--app', b'--scratch',
           b'-S', b'--workdir', b'-W', b'--no-mount'}


def byte_document(value: bytes) -> dict[str, str]:
    """Represent selectors/arguments without interpreting encoding or paths."""
    return {'encoding': 'base64', 'data': base64.b64encode(value).decode('ascii')}


def observe_apptainer_command(argv: tuple[bytes, ...]) -> dict[str, object]:
    """Decode the declared action subset from a complete byte-vector only."""
    if (not isinstance(argv, tuple)
            or any(not isinstance(value, bytes) or b'\0' in value for value in argv)):
        raise ValueError('Apptainer command requires a complete byte argument vector')
    result = dict(schema_version=SCHEMA, disposition='unresolved', action=None,
        image_selector=None, workload_arguments=None, options=None,
        reason='unsupported-or-incomplete-command-syntax', image_sha256=None,
        container_launch_outcome='unknown', container_membership_established=False)
    if len(argv) < 3 or argv[1] not in (b'exec', b'run', b'shell'):
        return result
    action = argv[1]
    index = 2
    while index < len(argv) and argv[index].startswith(b'-'):
        token = argv[index]
        if token == b'--':
            index += 1
            break
        if token in _FLAGS:
            index += 1
        elif token in _VALUES:
            if index + 1 >= len(argv) or not argv[index + 1] or argv[index + 1].startswith(b'-'):
                return result
            index += 2
        elif b'=' in token and token.split(b'=', 1)[0] in _VALUES and token.split(b'=', 1)[1]:
            index += 1
        else:
            return result
    if index >= len(argv) or not argv[index]:
        return result
    tail = argv[index + 1:]
    if (action == b'exec' and (not tail or not tail[0])) or (action == b'shell' and tail):
        return result
    return {**result, 'disposition': 'action-command-observed', 'action': action.decode('ascii'),
            'image_selector': byte_document(argv[index]),
            'workload_arguments': [byte_document(value) for value in tail],
            'options': [byte_document(value) for value in argv[2:index]], 'reason': None}
