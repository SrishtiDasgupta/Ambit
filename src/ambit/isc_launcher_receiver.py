"""Linux collector for local Slurm client receipts. Offline replay decides ownership."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import struct
import time

from .isc_campaign_call_witness import CREDENTIALS, private_path

ENDPOINT = Path("/run/ambit-launcher/receipts.sock")
FORMAT = re.compile(rb"1 (allocation|step) ([1-9][0-9]{0,9}) ([0-9]{1,10})")
# Linux x86-64 socket ABI. The qualification site uses 64-bit time_t.
TIMESTAMPNS = getattr(socket, "SO_TIMESTAMPNS", 35)
TIMESPEC = struct.Struct("=qq")
BOOT = Path("/proc/sys/kernel/random/boot_id")


def message(data: bytes) -> tuple[str, int, int]:
    fields = FORMAT.fullmatch(data)
    if not fields:
        raise ValueError("invalid wire record")
    kind = fields[1].decode()
    job, step = map(int, fields.groups()[1:])
    if job >= 0xfffffffe or step >= 2**32 or (kind == "allocation") != (step == 0xfffffffe):
        raise ValueError("unsupported job or step")
    return kind, job, step


def snapshot(kind: str, identifier: str) -> dict:
    argv = ["/usr/bin/scontrol", "-o", "show", kind, identifier]
    before = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    try:
        result = subprocess.run(argv, capture_output=True, timeout=2, check=False,
                                env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
        return dict(start=before, end=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
                    rc=result.returncode, stdout=result.stdout.decode(errors="replace"),
                    stderr=result.stderr.decode(errors="replace"))
    except (OSError, subprocess.TimeoutExpired) as error:
        return dict(start=before, error=str(error))


def receive_one(sock: socket.socket, uid: int, pins: dict) -> dict:
    data, ancillary, flags, _ = sock.recvmsg(96, socket.CMSG_SPACE(CREDENTIALS.size) + socket.CMSG_SPACE(TIMESPEC.size))
    row = dict(received_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME), raw=data.hex(),
               host=socket.gethostname(), boot=BOOT.read_text().strip())
    credentials = [CREDENTIALS.unpack(v) for level, kind, v in ancillary
                   if (level, kind, len(v)) == (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, CREDENTIALS.size)]
    try:
        if len(credentials) != 1 or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
            raise ValueError("incomplete datagram")
        pid, sender, gid = credentials[0]
        row.update(pid=pid, uid=sender, gid=gid)
        if sender != uid or pid <= 0:
            raise ValueError("unexpected sender")
        times = [TIMESPEC.unpack(v) for level, key, v in ancillary
                 if (level, key, len(v)) == (socket.SOL_SOCKET, TIMESTAMPNS, TIMESPEC.size)]
        if len(times) != 1 or not 0 <= times[0][1] < 1000000000:
            raise ValueError("missing kernel datagram timestamp")
        row["sent_realtime_ns"] = times[0][0] * 1000000000 + times[0][1]
        kind, job, step = message(data)
        proc = Path("/proc") / str(pid)
        pidfd = os.pidfd_open(pid)
        try:
            image = (proc / "exe").stat()
            launcher = "salloc" if kind == "allocation" else "srun"
            if (image.st_dev, image.st_ino) != pins[launcher]:
                raise ValueError("launcher image mismatch")
            row.update(kind=kind, job=job, step=step, launcher=launcher,
                       executable=[os.major(image.st_dev), os.minor(image.st_dev), image.st_ino],
                       start_ticks=int((proc/"stat").read_bytes().rsplit(b")", 1)[1].split()[19]),
                       sid=os.getsid(pid), pidns=(proc/"ns/pid").stat().st_ino)
            from .isc_launcher_guard import launcher_environment
            env_start = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            environment = launcher_environment(proc)
            env_end = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            if select.select([pidfd], [], [], 0)[0] or not os.path.samestat((proc/"exe").stat(), image):
                raise ValueError("sender changed during inspection")
            row["launcher_environment"] = dict(environment, pid=pid, start_ticks=row["start_ticks"],
                                               executable=row["executable"], host=row["host"], boot=row["boot"],
                                               inspection_start_ns=env_start, inspection_end_ns=env_end)
        finally:
            os.close(pidfd)
        if kind == "step":
            row["step_snapshot"] = snapshot("step", f"{job}.{step}")
        row["job_snapshot"] = snapshot("job", str(job))
        row["status"] = "received"
    except (OSError, ValueError, IndexError) as error:
        row.update(status="rejected", reason=str(error))
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--uid", required=True, type=int)
    parser.add_argument("--pins", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for path in (ENDPOINT.parent, args.output.parent, args.pins):
        private_path(path)
    digests = json.loads(args.pins.read_bytes())
    pins = {}
    for launcher in ("srun", "salloc"):
        executable = Path("/usr/bin") / launcher
        private_path(executable)
        with executable.open("rb") as stream:
            st = os.fstat(stream.fileno())
            if hashlib.sha256(stream.read()).hexdigest() != digests[launcher]:
                raise ValueError("launcher digest mismatch")
            pins[launcher] = st.st_dev, st.st_ino
    with args.output.open("x", encoding="utf-8") as journal, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        sock.setsockopt(socket.SOL_SOCKET, TIMESTAMPNS, 1)
        sock.bind(str(ENDPOINT))
        try:
            os.chmod(ENDPOINT, 0o622)
            while True:
                print(json.dumps(receive_one(sock, args.uid, pins), sort_keys=True), file=journal, flush=True)
        finally:
            ENDPOINT.unlink()


if __name__ == "__main__":
    main()
