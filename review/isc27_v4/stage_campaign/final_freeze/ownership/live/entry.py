"""Fixed disposable controls for the enrolled terminal and production ownership reader."""
import json
import os
from functools import partial
from pathlib import Path
import socket

from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions
from src.ambit.isc_campaign_call_witness import BoundarySender, FD_ENV
from src.ambit.isc_campaign_shell_receipts import ShellReceipts


def cases(root, **kwargs):
    project = Path('/nfshome/ambit-projects') / root.name / 'project' / 'loader-control'
    opts = '-p ambit -N1 -n1 -t 00:03:00 --chdir=/tmp'
    client = '/usr/bin/env SLURM_CONF=/opt/ambit/launcher-receipt-q1/slurm.conf'
    direct = f'{client} /usr/bin/srun {opts}'
    # The copy has the system libm bytes. Its location and effective owner differ.
    loader = (f'cd {project} && umask 077 && cp -- /usr/lib/x86_64-linux-gnu/libm.so.6 control-libm.so '
              '&& cmp -- /usr/lib/x86_64-linux-gnu/libm.so.6 control-libm.so '
              '&& stat -c "%u %a %i %n" control-libm.so && sha256sum control-libm.so '
              f'&& LD_PRELOAD={project}/control-libm.so {direct} -w white-lion-node3 /bin/sleep 2')
    shared = (f'{direct} -w white-lion-node1 /bin/sleep 3 & a=$!; '
              f'{direct} -w white-lion-node2 /bin/sleep 3 & b=$!; '
              'wait "$a"; x=$?; wait "$b"; y=$?; echo "$x $y"; test "$x:$y" = 0:0')
    rejected = """python3 -I -c "import socket; s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM); s.sendto(b'1 step 1 0','/run/ambit-launcher/receipts.sock')" """
    return [(name, command, {'timeout': 180}) for name, command in (
        ('direct', f'{direct} -w white-lion-node1 /bin/sleep 2'),
        ('allocator', f'{client} /usr/bin/salloc {opts} -w white-lion-node2 /usr/bin/srun -n1 /bin/sleep 2'),
        ('inert-library', loader), ('shared-session', shared),
        ('missing-receipt', f'/usr/bin/env SLURM_CONF=/etc/slurm/slurm.conf /usr/bin/srun {opts} -w white-lion-node4 /bin/sleep 2'),
        ('rejected-sender', rejected))]


def main(launch):
    control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')
    actions.cases = cases
    sender = BoundarySender(socket.socket(fileno=int(os.environ.pop(FD_ENV))))
    control.ShellReceipts = partial(ShellReceipts, boundary_sender=sender)
    root = Path('/nfshome/user_srishti') / launch.name
    try:
        control.main(root, subset='name-independent')
        journal = root/'journal'
        messages, exits = [], {}
        for call, _, _ in cases(root):
            row = json.loads((journal/(call+'-transcript.json')).read_bytes())
            messages.extend([dict(role='assistant',tool_calls=[dict(id=call,type='function',function=dict(
                name='terminal',arguments=json.dumps(row['arguments'])))]),dict(role='tool',tool_call_id=call,content=row['returned'])])
            exits[call] = json.loads(row['returned']).get('exit_code')
        (journal/'hermes-outcome.json').write_text(json.dumps(dict(kind='fixed qualification',completed=True,
            failed=any(rc != 0 for rc in exits.values()), interrupted=False,
            turn_exit_reason='fixed controls returned',messages=messages,exits=exits)))
    finally:
        sender.finish()
