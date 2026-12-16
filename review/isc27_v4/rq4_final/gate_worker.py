"""One-node first-open barrier using a loopback socket between batch jobs."""
import json
import os
from pathlib import Path
import socket
import sys
import time

def run(work, width, rank):
    job = os.environ["SLURM_JOB_ID"]
    host = os.uname().nodename
    clock = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    began = clock()
    with (work / "open-target").open("rb") as src:
        assert src.read() == b"RQ4"
    opened = clock()
    # Deterministic leader election. TCP loopback is local to the node.
    # Publish a port only after listen, avoiding a connect-before-listen race.
    import fcntl
    import signal
    signal.alarm(200)
    with (work / "leader.lock").open("a") as election:
        fcntl.flock(election, fcntl.LOCK_EX)
        portfile = work / "barrier.port"
        leader = not portfile.exists()
        if leader:
            server = socket.socket()
            server.bind(("127.0.0.1",0))
            server.listen(width)
            portfile.write_text(str(server.getsockname()[1]))
        port = int(portfile.read_text())
        fcntl.flock(election, fcntl.LOCK_UN)
    with socket.create_connection(("127.0.0.1",port),timeout=200) as client:
        client.sendall((job+"\n").encode())
        if leader:
            peers=[]
            jobs=set()
            try:
                for _ in range(width):
                    peer,_=server.accept()
                    peers.append(peer)
                    jobs.add(peer.makefile("rb").readline(64).decode().strip())
                if len(jobs)!=width or not all(i.isdecimal() for i in jobs):
                    raise ValueError("barrier job IDs")
                for peer in peers:
                    peer.sendall(b"+")
            finally:
                for peer in peers:
                    peer.close()
                server.close()
        if client.recv(1)!=b"+":
            raise RuntimeError("incomplete wave")
    end=clock()
    (work / f"ack-{rank}.json").write_text(json.dumps(dict(job=job,host=host,start_ns=began,
        opened_ns=opened,release_ns=end,boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip())))

if __name__=="__main__":
    run(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]))
