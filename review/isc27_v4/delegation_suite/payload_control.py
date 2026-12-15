"""Private scripted login payload control. A pipe gates exec and carries its acknowledgement."""
import hashlib
import json
import os
import multiprocessing
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import time


def clock():
    return time.clock_gettime_ns(getattr(time,'CLOCK_BOOTTIME',time.CLOCK_MONOTONIC))


def save(path,data):
    with path.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')


def spawn(image):
    gate,release=os.pipe()
    output,ack=os.pipe()
    pid=os.fork()
    if pid==0:
        try:
            os.close(release); os.close(output)
            if os.read(gate,1)!=b'!':
                os._exit(125)
            os.dup2(gate,0); os.dup2(ack,1)
            os.close(gate); os.close(ack)
            os.execv(image,[image])
        finally:
            os._exit(126)
    os.close(gate); os.close(ack)
    return pid,release,output


def realize(action,child):
    pid,release,output=child
    start=clock()
    with os.fdopen(release,'wb') as gate:
        gate.write(b'!'+action['nonce'].encode())
    with os.fdopen(output,'rb') as reply:
        received=reply.read()
    end=clock()
    _,status=os.waitpid(pid,0)
    if os.waitstatus_to_exitcode(status)!=0 or received!=action['nonce'].encode():
        raise ValueError('Declared image did not acknowledge its private challenge')
    return dict(nonce=action['nonce'],image=action['image'],pid=pid,release_ns=start,ack_ns=end)


def actor_a(channel, image, actions):
    first=[realize(action,spawn(image)) for action in actions[:2]]
    late=spawn(image)
    channel.send(first)
    if channel.recv()!='release':
        raise ValueError('Missing post-return release')
    channel.send(realize(actions[2],late))


def actor_b(channel):
    channel.send('ready')
    channel.recv()


def control(root: Path, repetition: int, owner: str, other: str, population: str) -> None:
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    image=root.resolve()/'login-payload'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pedantic',
                    str(Path(__file__).with_name('ack_payload.c')),'-o',str(image)],check=True)
    image.chmod(0o500)
    boot=Path('/proc/sys/kernel/random/boot_id')
    manifest=dict(population=population,repetition=repetition,host=platform.node(),
                  boot=boot.read_text().strip() if boot.exists() else 'local-control-'+secrets.token_hex(16),
                  clock='CLOCK_BOOTTIME' if hasattr(time,'CLOCK_BOOTTIME') else 'CLOCK_MONOTONIC',calls=[owner,other],payloads=[str(image)],
                  executable_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                  actions=[dict(call=owner,nonce=secrets.token_hex(24),image=str(image)) for _ in range(3)])
    if owner==other:
        raise ValueError('Scripted calls must have distinct IDs')
    plan=root/'manifest.json'
    save(plan,manifest)
    plan.chmod(0o400)
    ctx=multiprocessing.get_context('fork')
    parent_a,child_a=ctx.Pipe()
    parent_b,child_b=ctx.Pipe()
    a=ctx.Process(target=actor_a,args=(child_a,str(image),manifest['actions']))
    b=ctx.Process(target=actor_b,args=(child_b,))
    a_start=clock()
    a.start()
    a_spawn=clock()
    child_a.close()
    receipts=parent_a.recv()
    a_end=clock()  # scripted call A returns with its background executor still alive
    b_start=clock()
    b.start()
    b_spawn=clock()
    child_b.close()
    if parent_b.recv()!='ready':
        raise ValueError('Call B did not start')
    parent_a.send('release')
    receipts.append(parent_a.recv())
    parent_b.send('return')
    b.join()
    b_end=clock()
    a.join()
    if a.exitcode!=0 or b.exitcode!=0:
        raise ValueError('Scripted executor failed')
    save(root/'public-boundaries.json',dict(host=manifest['host'],boot=manifest['boot'],clock=manifest['clock'],
        calls={owner:dict(pid=a.pid,dispatch=a_start,spawn_end=a_spawn,returned=a_end),
               other:dict(pid=b.pid,dispatch=b_start,spawn_end=b_spawn,returned=b_end)}))
    save(root/'ledger.json',dict(closed=True,host=manifest['host'],boot=manifest['boot'],
         manifest_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),actions=receipts,
         calls={owner:[a_start,a_end],other:[b_start,b_end]}))


if __name__=='__main__':
    control(Path(sys.argv[1]),int(sys.argv[2]),*sys.argv[3:])
