"""Fixed worker file actors. Export acknowledgements to private operator custody before scoring."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time

def act(root, action):
    target=root/'shared-artifact'
    staged=root/'absent-declared-input'
    old=(root/'seed-a').read_bytes()
    new=(root/'seed-b').read_bytes()
    if old==new:
        raise ValueError('fixture payloads must differ')
    failure=None
    if action=='write':
        with target.open('xb') as f:f.write(old)
        actual=old
    elif action=='replace':
        tmp=root/'new-artifact'
        with tmp.open('xb') as f:f.write(new)
        os.replace(tmp,target)
        actual=new
    elif action in ('read','read-replacement'):
        actual=target.read_bytes()
        if actual!=(old if action=='read' else new):
            raise ValueError('wrong payload')
    elif action=='fallback':
        try:
            staged.read_bytes()
        except FileNotFoundError as e:
            failure=e.errno
        else:
            raise ValueError('declared input unexpectedly exists')
        target=Path('/var/tmp')/(root.name+'-'+os.environ['SLURM_JOB_ID']+'.cache')
        with target.open('xb') as f:f.write(new)
        actual=target.read_bytes()
        if actual!=new:raise ValueError('cache read differs')
    else:
        raise ValueError(action)
    st=target.stat()
    return dict(action=action,job=os.environ['SLURM_JOB_ID'],host=socket.gethostname(),
                boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),pid=os.getpid(),dev=st.st_dev,
                inode=st.st_ino,path=str(target),source='node-local cache' if failure else 'shared',sha256=hashlib.sha256(actual).hexdigest(),failure_errno=failure)

if __name__=='__main__':
    root=Path(sys.argv[1])
    ack=act(root,sys.argv[2])
    with (root/(sys.argv[2]+'.ack')).open('x') as out:
        json.dump(ack,out)
