"""Scripted actions and independent acknowledgements for the container fixture."""
import errno
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

PORT = 45281

def exercise(root, job, write):
    path = root / "h.dat"
    payload = (root / "seed-a.input").read_bytes()
    ack = dict(job=job, path=str(path), pid=os.getpid(), pid_ns=os.readlink("/proc/self/ns/pid"))
    if write:
        with path.open("xb") as output:
            if output.write(payload) != len(payload):
                raise OSError("short write")
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            listener.bind(("127.0.0.1",PORT))
            listener.listen(1)
            listener.settimeout(5)
            with socket.socket() as client:
                client.settimeout(5)
                client.connect(("127.0.0.1",PORT))
                client.sendall(b"H")
                peer,_=listener.accept()
                with peer:
                    peer.settimeout(5)
                    if peer.recv(1)!=b"H":
                        raise ValueError("listener acknowledgement missing")
        ack.update(address="127.0.0.1",port=PORT,connected=True,missing=str(root/"missing"))
        try:
            with (root/"missing").open("rb"):
                raise ValueError("unexpected fixture input")
        except FileNotFoundError as e:
            if e.errno != errno.ENOENT:
                raise
            ack["errno"]=e.errno
    else:
        if path.read_bytes()!=payload:
            raise ValueError("read content differs from independently staged challenge")
    ack.update(inode=path.stat().st_ino,sha256=hashlib.sha256(payload).hexdigest())
    with (root/("writer.ack" if write else "reader.ack")).open("x") as output:
        json.dump(ack,output)

if __name__=="__main__":
    action,root,job=sys.argv[1:]
    if action not in ("write","read") or not job.isdecimal():
        raise ValueError("invalid actor")
    exercise(Path(root),job,action=="write")
