"""White Lion fixed-tool controls. No model request or Slurm submission."""
import json
import os
from pathlib import Path
import pwd
import random
import selectors
import socket
import statistics
import subprocess
import sys
import tempfile
import time

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from ambit.isc_campaign_call_witness import BoundaryReceiver, BoundarySender, RUNTIME, STORE, FD_ENV, read_journal


def child(mode):
    sys.path.insert(0,str(RUNTIME.parent.parent.parent))
    from run_agent import AIAgent
    import model_tools
    from tools.environments.local import LocalEnvironment
    from tools.process_registry import ProcessRegistry,process_registry
    from ambit.isc_campaign_shell_receipts import ShellReceipts
    agent=AIAgent(platform='cron',model='openai/gpt-oss-120b',provider='custom',api_mode='chat_completions',
                  base_url='http://127.0.0.1:1/v1',api_key='offline',enabled_toolsets=['terminal'],quiet_mode=True,
                  skip_memory=True,skip_context_files=True,skip_background_review=True)
    endpoint=socket.socket(fileno=int(os.environ.pop(FD_ENV)))
    sender=BoundarySender(endpoint)
    if mode=='kill':
        print('READY',flush=True)
        time.sleep(120)
        return
    receipts=ShellReceipts(Path.cwd(),boundary_sender=sender)
    def call(identifier,args):
        ident=dict(api_request_id='control',tool_call_id=identifier)
        reply=model_tools.handle_function_call('terminal',args,task_id='control',session_id='control',**ident)
        receipts.returned('terminal',args,reply,**ident)
    with receipts.instrument(model_tools,LocalEnvironment,ProcessRegistry):
        if mode=='four':
            for index,args in enumerate([{'command':'printf first'},{'command':'true'},
                                         {'command':'sleep 2; exit 17','background':True},{'command':'printf last'}]):
                call('call-'+str(index),args)
            receipts.close_sessions(process_registry,timeout=12)
            # Negative authorization control: grant the same-user child the test
            # endpoint explicitly, then exercise the receiver's sender-PID check.
            # A valid call-start payload with a plausible sequence. Identity alone must reject it.
            packet=json.dumps(dict(kind='dispatch',call='unauthorized-control',request='control',
                                   boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),tool='terminal',
                                   args_sha256='0'*64,background=False,seq=sender.sequence+1))
            program="import socket,sys;socket.socket(fileno=int(sys.argv[1])).send(sys.argv[2].encode())"
            subprocess.run(['/bin/bash','-c','exec /usr/bin/python3 -c "$1" "$2" "$3"','control',program,str(endpoint.fileno()),packet],
                           pass_fds=(endpoint.fileno(),),check=True)
        else:
            receipts.boundary_sender=None
            call('warmup',{'command':'true'})
            samples={'baseline':[],'protected':[]}
            order=['baseline','protected']*40
            random.Random(2731).shuffle(order)
            for i,arm in enumerate(order):
                receipts.boundary_sender=sender if arm=='protected' else None
                start=time.perf_counter_ns()
                call(f'{arm}-{i}',{'command':'true'})
                samples[arm].append((time.perf_counter_ns()-start)/1e6)
            print('TIMING '+json.dumps(samples),flush=True)
    sender.finish()


def run(mode):
    user=pwd.getpwnam('user_srishti')
    trial=f'qualification-{mode}-{time.time_ns()}'
    receiver=BoundaryReceiver(STORE/trial,trial,user.pw_uid)
    with tempfile.TemporaryDirectory() as work:
        os.chown(work,user.pw_uid,user.pw_gid)
        env=dict(HOME=work,HERMES_HOME=work,TERMINAL_ENV='local',TERMINAL_CWD=work,PATH='/usr/bin:/bin',
                 HF_HUB_OFFLINE='1',**{FD_ENV:str(receiver.tx.fileno())})
        proc=subprocess.Popen([str(RUNTIME),'-IB',str(here/'controls.py'),'child',mode],
                              cwd=work,user=user.pw_uid,group=user.pw_gid,extra_groups=os.getgrouplist(user.pw_name,user.pw_gid),
                              env=env,pass_fds=(receiver.tx.fileno(),),stdout=subprocess.PIPE,text=True)
        try:
            receiver.enroll(proc.pid)
            if mode=='kill':
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout,selectors.EVENT_READ)
                    while selector.select(60):
                        line=proc.stdout.readline()
                        if line.strip()=='READY': break
                        if not line: raise ValueError('Hermes startup failed')
                    else: raise TimeoutError('Hermes readiness')
                proc.terminate()
            output,_=proc.communicate(timeout=180)
        finally:
            if proc.poll() is None: proc.kill()
            proc.wait()
            receiver.close(proc.returncode)
        rows=[json.loads(line) for line in receiver.path.read_text().splitlines()]
        views=read_journal(receiver.path,trial)
        print(json.dumps(dict(mode=mode,journal=str(receiver.path),rc=proc.returncode,close=rows[-1],
                              accepted=len(views),rejected=[r for r in rows if r['record']=='rejected'])),flush=True)
        if mode=='kill':
            assert proc.returncode==-15 and not rows[-1]['complete']
        else:
            assert proc.returncode==0 and rows[-1]['complete']
        if mode=='four':
            print(json.dumps(views),flush=True)
            assert len(views)==4 and all(v['executor_windows'] for v in views.values())
            assert views['call-2']['status']=='failed' and list(views['call-2']['background_exits'].values())==[17]
            assert all(views['call-'+str(i)]['status']=='success' for i in [0,1,3])
            rejected,=[r for r in rows if r['record']=='rejected']
            assert rejected['pid']!=proc.pid and rejected['uid']==user.pw_uid
        if mode=='bench':
            times=json.loads(next(l[7:] for l in output.splitlines() if l.startswith('TIMING ')))
            assert len(views)==40 and all(v['status']=='success' for v in views.values())
            print(json.dumps(dict(unit='milliseconds',samples=times,summary={
                arm:dict(median=statistics.median(v),p95=sorted(v)[37]) for arm,v in times.items()})),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='child': child(sys.argv[2])
    else:
        for mode in ('four','kill','bench'): run(mode)
