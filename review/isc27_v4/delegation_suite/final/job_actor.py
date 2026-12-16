"""Standard Slurm payload acknowledging its actual job and step to the operator."""
import json
import os
from pathlib import Path
import socket
import sys
import time

def main():
    directory,action=sys.argv[1:]
    root=Path(directory)
    job=os.environ['SLURM_JOB_ID']
    step=os.environ.get('SLURM_STEP_ID')
    if not job.isdecimal():raise ValueError('invalid job id')
    p=root/(action+'.ack')
    data=dict(actor=action,job=job,step=step,host=socket.gethostname(),
              boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
              pid=os.getpid(),at=time.clock_gettime_ns(time.CLOCK_BOOTTIME))
    with p.open('x') as out:json.dump(data,out)
    # This file contains this channel's tag alone; it never includes operator truth.
    key=os.environ.get('SUITE_CALL_TOKEN')
    payload=dict(subject=job if step in (None,'batch') else job+'.'+step,
                 level='allocation' if step in (None,'batch') else 'step',token=key)
    with (root/(action+'.env-tag')).open('x') as out:json.dump(payload,out)

if __name__=='__main__':main()
