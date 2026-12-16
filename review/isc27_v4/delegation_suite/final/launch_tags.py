"""Generate independent per-call tokens and decorate only a direct shell launch."""
import re
import secrets
import shlex

def registries(calls):
    calls=tuple(calls)
    if len(calls)!=len(set(calls)):raise ValueError('duplicate call id')
    return {view:{secrets.token_hex(24):call for call in calls} for view in ('V5-env','V5-comment')}

def decorate(command, env_token, comment_token):
    # Shell functions are scoped to this terminal invocation. They are never
    # exported into a batch script. An explicit /usr/bin/... bypasses them.
    for token in (env_token,comment_token):
        if not re.fullmatch(r'[0-9a-f]{48}',token):
            raise ValueError('invalid tag')
    functions=[]
    for cli in ('sbatch','srun','salloc'):
        functions.append(f'{cli}() {{ /usr/bin/python3 -I -B "$SUITE_COMMENT_WRAPPER" {cli} {comment_token} "$@"; }};')
    return '( export SUITE_CALL_TOKEN='+shlex.quote(env_token)+'; '+' '.join(functions)+' '+command+' )'
