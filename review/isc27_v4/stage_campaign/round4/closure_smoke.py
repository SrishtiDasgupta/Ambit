"""Use the pinned Hermes registry, real workload UID and authenticated receiver."""
import json
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import tempfile

root = Path(__file__).parent
sys.path.insert(0, str(root/'controls.pyz'))
from src.ambit.isc_campaign_call_witness import BoundaryReceiver, RUNTIME

child = """
import ctypes, json, os, socket, sys, time
from pathlib import Path
bundle, endpoint = map(int,sys.argv[1:])
os.set_inheritable(bundle, False)
assert ctypes.CDLL(None).prctl(4,0,0,0,0) == 0
sys.path[:0] = [f'/proc/self/fd/{bundle}', str(Path(sys.executable).parents[2])]
from tools.process_registry import process_registry, ProcessRegistry
from tools.environments.local import LocalEnvironment
from src.ambit.isc_campaign_call_witness import BoundarySender
from src.ambit.isc_campaign_shell_receipts import ShellReceipts
import model_tools
work = Path.cwd()
sender = BoundarySender(socket.socket(fileno=endpoint))
receipt = ShellReceipts(work, boundary_sender=sender)
sessions = []
def terminal(name,args,**identity):
    session = process_registry.spawn_local(args['command'], cwd=str(work))
    sessions.append(session)
    receipt.returned(name,args,{'session_id':session.id,'exit_code':0},**identity)
with receipt.instrument(model_tools, LocalEnvironment, ProcessRegistry):
    call = receipt.dispatch(terminal)
    for i,command in enumerate(('exit 17', 'exec sleep 90')):
        call('terminal', {'command':command}, api_request_id='r',tool_call_id=str(i))
    sessions[0].process.wait(timeout=10)
    receipt.close_sessions(process_registry)
    assert all(s.process.poll() is not None for s in sessions)
sender.finish()
"""

if __name__ == '__main__':
    user = pwd.getpwnam('user_srishti')
    with tempfile.TemporaryDirectory() as work, (root/'controls.pyz').open('rb') as package:
        os.chown(work,user.pw_uid,user.pw_gid)
        receiver = BoundaryReceiver(root/'journal', 'closure-control', user.pw_uid)
        endpoint = receiver.tx.fileno()
        proc = subprocess.Popen([str(RUNTIME),'-IB','-c',child,str(package.fileno()),str(endpoint)],
                                pass_fds=(package.fileno(), endpoint), user=user.pw_uid,
                                group=user.pw_gid, extra_groups=[], cwd=work,
                                env={'HOME':work,'HERMES_HOME':work,'PATH':'/usr/bin:/bin'})
        receiver.enroll(proc.pid)
        receiver.close(proc.wait(timeout=90))
        records = [json.loads(s) for s in receiver.path.read_text().splitlines()]
        assert records[-1]['complete'], records[-1]
        exits = [r['event'] for r in records if r.get('event',{}).get('kind')=='session-exit']
        assert len(exits)==2 and {e['call'] for e in exits}=={'0','1'}
        codes = {e['call']:e['code'] for e in exits}
        print(json.dumps(codes))
        assert codes['0']==17 and codes['1'] in (-signal.SIGTERM,-signal.SIGKILL)
