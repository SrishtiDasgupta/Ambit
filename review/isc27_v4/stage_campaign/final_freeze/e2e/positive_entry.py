"""One fixed submission through the enrolled terminal, with an explicit project script."""
import json
import os
from functools import partial
from pathlib import Path
import socket
from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions
from src.ambit.isc_campaign_call_witness import BoundarySender, FD_ENV
from src.ambit.isc_campaign_shell_receipts import ShellReceipts


def cases(root, **kwargs):
    project = Path('/nfshome/ambit-projects')/root.name/'project'
    command = (f'cd {project} && /usr/bin/env -i PATH=/usr/bin:/bin HOME=/nfshome/user_srishti '
               'SLURM_CONF=/opt/ambit/launcher-receipt-q1/slurm.conf AMBIT_CONTROL=project_script '
               f'/usr/bin/sbatch --parsable --wait --partition=ambit --nodes=1 --ntasks=1 '
               f'--time=00:04:00 --nodelist=white-lion-node3 --output=/dev/null {project}/positive.sbatch')
    return [('project-submit',command,{'timeout':220})]


def main(launch):
    control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')
    actions.cases = cases
    sender=BoundarySender(socket.socket(fileno=int(os.environ.pop(FD_ENV))))
    control.ShellReceipts=partial(ShellReceipts,boundary_sender=sender)
    root=Path('/nfshome/user_srishti')/launch.name
    try:
        control.main(root,subset='name-independent')
        journal=root/'journal'
        row=json.loads((journal/'project-submit-transcript.json').read_bytes())
        reply=json.loads(row['returned'])
        (journal/'hermes-outcome.json').write_text(json.dumps(dict(kind='fixed qualification', completed=True,
            failed=reply.get('exit_code')!=0,interrupted=False,turn_exit_reason='fixed control returned',
            messages=[dict(role='assistant',tool_calls=[dict(id='project-submit',type='function',function=dict(
            name='terminal',arguments=json.dumps(row['arguments'])))]),dict(role='tool',tool_call_id='project-submit',
            content=row['returned'])])))
    finally:
        sender.finish()
