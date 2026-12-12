"""Fixed enrolled Hermes calls for the disposable qualification."""
from functools import partial
import json
import os
from pathlib import Path
import socket
import sys
import zipfile

from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions
from src.ambit.isc_campaign_call_witness import BoundarySender, FD_ENV
from src.ambit.isc_campaign_shell_receipts import ShellReceipts


def cases(root, **kwargs):
    shared = Path('/nfshome/user_srishti') / root.name
    with zipfile.ZipFile(__loader__.archive) as z:
        for name in ('network.sh','udp_control.py'):
            (shared/name).write_bytes(z.read(name))
    client = 'export SLURM_CONF=/opt/ambit/launcher-receipt-q1/slurm.conf; '
    opts = '-p ambit -N1 -n1 -t 00:04:00'
    project = Path('/nfshome/ambit-projects')/root.name/'project'
    staged = sorted((project/'inputs').glob('*.nc'))[0]
    child = shared/'qualification-child.sbatch'
    child.write_text(f'#!/bin/bash\nset -eu\ncd {shared}\nbash network.sh\n')
    parent = shared/'qualification-parent.sbatch'
    parent.write_text(f'#!/bin/bash\nset -eu\nhead -c1 {staged} >/dev/null\n'
                      f'sbatch --parsable --wait {opts} -w white-lion-node4 -o {shared}/worker.log {child}\n')
    return [
        ('direct',client+f'srun {opts} -w white-lion-node1 head -c1 {staged} >/dev/null',{'timeout':175}),
        ('allocator',client+f'salloc {opts} -w white-lion-node2 srun -n1 head -c1 {staged} >/dev/null',{'timeout':175}),
        ('login-network',f'cd {shared} && bash network.sh',{'timeout':85}),
        ('batch',client+f'sbatch --parsable --wait {opts} -w white-lion-node3 -o {shared}/parent.log {parent}',{'timeout':255}),
        ('worker-result',f'cat {shared}/parent.log {shared}/worker.log',{'timeout':20}),
    ]


def main(launch):
    control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')
    actions.cases = cases
    sender = BoundarySender(socket.socket(fileno=int(os.environ.pop(FD_ENV))))
    control.ShellReceipts = partial(ShellReceipts, boundary_sender=sender)
    root = Path('/nfshome/user_srishti')/launch.name
    try:
        control.main(root, subset='name-independent')
        journal = root/'journal'
        messages = []
        exits = {}
        for call in ('direct','allocator','login-network','batch','worker-result'):
            record = json.loads((journal/(call+'-transcript.json')).read_bytes())
            messages.append(dict(role='assistant',tool_calls=[dict(id=call,type='function',function=dict(
                name='terminal',arguments=json.dumps(record['arguments'])))]))
            messages.append(dict(role='tool',tool_call_id=call,content=record['returned']))
            exits[call] = json.loads(record['returned']).get('exit_code')
        (journal/'hermes-outcome.json').write_text(json.dumps(dict(kind='fixed qualification',messages=messages,
            completed=True,failed=any(code != 0 for code in exits.values()), interrupted=False,
            turn_exit_reason='fixed controls returned', exits=exits)))
    finally:
        sender.finish()
