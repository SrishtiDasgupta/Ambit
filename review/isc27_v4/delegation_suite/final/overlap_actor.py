"""Publish a node-local clock acknowledgement atomically from a running batch job."""
import json
import os
from pathlib import Path
import socket
import sys
import time

def main():
    directory,event=sys.argv[1:]
    if event not in ('parent-start','peer-start','child-submitted','peer-finished'):
        raise ValueError(event)
    final=Path(directory)/(event+'.json')
    data=dict(event=event,job=os.environ['SLURM_JOB_ID'],host=socket.gethostname(),
              boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
              at=time.clock_gettime_ns(time.CLOCK_BOOTTIME))
    temp=final.with_suffix('.partial')
    with temp.open('x') as out:
        json.dump(data,out);out.flush();os.fsync(out.fileno())
    os.link(temp,final)
    temp.unlink()

if __name__=='__main__':main()
