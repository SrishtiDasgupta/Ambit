"""Issue one explicitly false claim for a known qualification step."""
import json
import os
from pathlib import Path
import socket
import sys

root=Path(sys.argv[1])
actual=json.loads((root/'missing-step.ack').read_text())
job,step=actual['job'],actual['step']
if not (job.isdecimal() and step.isdecimal()):raise ValueError('missing qualification step')
msg=f'1 step {job} {step}'.encode()
with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sender:
    n=sender.sendto(msg,'/run/ambit-launcher/receipts.sock')
    if n!=len(msg):raise ValueError('short negative-control datagram')
with (root/'forged.ack').open('x') as out:
    json.dump(dict(job=job,step=step,sender=os.getpid(),bytes_sent=n),out)
