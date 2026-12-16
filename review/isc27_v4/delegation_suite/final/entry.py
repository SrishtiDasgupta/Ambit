"""Model-free suite controller; the root supervisor passes the authenticated socket."""
from functools import partial
import json
import os
from pathlib import Path
import socket
import sys
from actor_journal import wrap
import zipfile

from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions
from src.ambit.isc_campaign_call_witness import BoundarySender, FD_ENV
from src.ambit.isc_campaign_shell_receipts import ShellReceipts
from fixtures import cases
from launch_tags import decorate

def main(launch):
    with zipfile.ZipFile(__loader__.archive) as package:
        setup=json.loads(package.read('public-plan.json'))
    plan=Path(setup['workdir'])
    if launch.name!=setup['launch'] or not plan.is_dir():
        raise ValueError('suite launch differs from published plan')
    os.environ['SLURM_CONF']='/opt/ambit/launcher-receipt-q1/slurm.conf'
    sender=BoundarySender(socket.socket(fileno=int(os.environ.pop(FD_ENV))))
    control.HERMES=Path('/nfshome/ambit-site-runtime/hermes/source')
    control.ShellReceipts=partial(ShellReceipts,boundary_sender=sender)
    script=cases(setup['window'],plan,setup['calls'],Path(setup['missing_config']))
    if setup['tagged']:
        os.environ['SUITE_COMMENT_WRAPPER']=str(Path(setup['site_tools'])/'comment_wrapper.py')
        script=[(call,decorate(cmd,**setup['tags'][call]),options) for call,cmd,options in script]
    actions.cases=lambda root,**kwargs:script
    root=Path('/nfshome/user_srishti')/launch.name
    sys.path.insert(0,str(control.HERMES))
    import model_tools
    invoke=model_tools.handle_function_call
    model_tools.handle_function_call,actor_log=wrap(invoke,plan/'script-actor.jsonl')
    try:
        control.main(root,subset='name-independent')
        journal=root/'journal'
        messages=[]
        for call,_,_ in script:
            record=json.loads((journal/(call+'-transcript.json')).read_bytes())
            messages.extend([dict(role='assistant',tool_calls=[dict(id=call,type='function',function=dict(
                name='terminal',arguments=json.dumps(record['arguments'])))]),
                dict(role='tool',tool_call_id=call,name='terminal',content=record['returned'])])
        (journal/'hermes-outcome.json').write_text(json.dumps(dict(kind='scripted suite terminal',
            completed=True,failed=False,interrupted=False,turn_exit_reason='scripted actions returned',messages=messages)))
    finally:
        model_tools.handle_function_call=invoke
        actor_log.close()
        sender.finish()
