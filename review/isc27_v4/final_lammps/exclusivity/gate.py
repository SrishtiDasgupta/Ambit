"""White Lion operator-host gate for all invocations using the site Ansible inventory."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

STATE = Path.home()/'.local/state/ambit-white-lion-gate'
TOKEN = 'AMBIT_WHITE_LION_PROTOCOL_TOKEN'

@contextlib.contextmanager
def locked(state, mode):
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (state/'access.lock').open('a+') as handle:
        try:
            fcntl.flock(handle,mode | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('White Lion UID reserved by another operation') from exc
        if (state/"recovery-required").exists():
            raise RuntimeError("Boundary proof incomplete; operator recovery required")
        yield

@contextlib.contextmanager
def reserve(state,label):
    with locked(state,fcntl.LOCK_EX):
        path=state/'owner.json'
        token=secrets.token_hex(32)
        with path.open('x') as out:
            json.dump(dict(label=label,token=token),out)
        try:
            yield token
        finally:
            path.unlink()

@contextlib.contextmanager
def enter(state,token):
    owner=state/'owner.json'
    if token and owner.exists() and secrets.compare_digest(json.loads(owner.read_bytes())['token'],token):
        yield
        return
    with locked(state,fcntl.LOCK_SH):
        if owner.exists():
            raise RuntimeError('Unreleased White Lion reservation requires operator review')
        yield

def run(args):
    with reserve(STATE,args[0]) as token:
        return subprocess.call(args[1:],env=dict(os.environ,**{TOKEN:token}))

if __name__=='__main__':
    sys.exit(run(sys.argv[1:]))
