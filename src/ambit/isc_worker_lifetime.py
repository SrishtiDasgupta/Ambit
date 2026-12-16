"""One node-owned callback endpoint and one native collector group per enrolled allocation."""
from contextlib import contextmanager
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import select
import socket
import stat


class JobProcesses:
    """Fork from the single-threaded watcher before native capture mutates process globals."""
    def __init__(self):
        self.children = {}
        self.context = multiprocessing.get_context("fork")

    def start(self, job, target, *args):
        if job in self.children:
            raise ValueError(f"duplicate worker capture for job {job}")
        child = self.context.Process(target=target, args=args, name=f"capture-job-{job}")
        child.start()
        self.children[job] = child

    def __enter__(self):
        return self

    def __exit__(self, *_):
        failed = []
        for job, child in self.children.items():
            child.join()
            if child.exitcode:
                failed.append(f"job {job} exit {child.exitcode}")
            child.close()
        if failed:
            raise RuntimeError(", ".join(failed))


def notice_destination(root: Path, job: int) -> Path | None:
    directory = root / f"job-{job}"
    if (directory / "enrolled").is_file():
        return directory / "notices"
    return None


def route_notices(root, receiver, stopped):
    from src.ambit.slurm_observer_notice import receive_slurm_observer_notice
    from src.ambit.slurm_observer_service import ObserverNoticeJournal

    journals = {}
    counts = {}
    ignored = 0

    def journal(path):
        if path not in journals:
            journals[path] = ObserverNoticeJournal(path, maximum_bytes=67108864)
        return journals[path]

    def retain(record):
        nonlocal ignored
        path = notice_destination(root, record["notice"]["job_id"])
        if path is None:
            ignored += 1
        else:
            journal(path).retain(record)

    healthy = False
    try:
        # Drain pending datagrams after every enrolled job has retired.
        while True:
            if not select.select([receiver], [], [], .1)[0]:
                if stopped.is_set():
                    break
                continue
            receipt = receive_slurm_observer_notice(receiver, retain)
            counts[receipt.disposition] = counts.get(receipt.disposition, 0) + 1
            if receipt.disposition in ("receive-failed", "context-failed", "storage-failed"):
                raise RuntimeError(f"node callback routing failed: {receipt}")
        for enrolled in root.glob("job-*/enrolled"):
            journal(enrolled.parent / "notices")
        healthy = True
    finally:
        for path, output in journals.items():
            try:
                output.finish(dict(stop_reason="requested" if healthy else "router-failed",
                                   counts={"retained": output.records_retained}), healthy=healthy)
            finally:
                output.close()
        (root / "notice-routing.json").write_text(json.dumps(dict(
            healthy=healthy, dispositions=counts, outside_enrollment=ignored), sort_keys=True))


@contextmanager
def worker_notices(root, endpoint):
    directory = endpoint.parent
    directory.mkdir(mode=0o700, exist_ok=True)
    metadata = directory.lstat()
    if metadata.st_uid or metadata.st_mode != stat.S_IFDIR | 0o700:
        raise ValueError("observer endpoint requires a private root directory")
    owner = directory / "owner.json"
    with owner.open("x") as stream:
        json.dump({"session_id": root.name}, stream)
    context = multiprocessing.get_context("fork")
    stop = context.Event()
    identity = None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
            receiver.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            receiver.bind(str(endpoint))
            identity = endpoint.lstat()
            os.chmod(endpoint, 0o600)
            child = context.Process(target=route_notices, args=(root, receiver, stop))
            child.start()
            try:
                yield child
            finally:
                stop.set()
                child.join()
                code = child.exitcode
                child.close()
                if code:
                    raise RuntimeError(f"worker callback router exit {code}")
    finally:
        if identity and os.path.samestat(identity, endpoint.lstat()):
            endpoint.unlink()
        owner.unlink()


def capture_enrolled(root, job, ready, **_):
    from isc_scope_e1_live import STACK, cgroup_scope, native_capture, scoped_release
    from src.ambit.slurm_observer_deployment import optional_stack, read_active_stack

    target = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope") / ("job_" + job)
    if not (target / "step_extern").is_dir():
        raise ValueError("allocation has no early extern cgroup")
    release = scoped_release(root, cgroup_scope(root, "slurm-job", job))
    fixed = Path(json.loads((root / "staged.json").read_bytes())["fixed_observer"])
    expected = optional_stack(fixed)
    def verify():
        if read_active_stack(STACK, service_directory_owner=(128, 128)) != expected:
            raise ValueError("node observer plugstack changed during worker capture")
    verify()
    report = native_capture(root, release, ready, lambda: not target.exists())
    verify()
    return dict(report, job=job, stack_restored=True, stack_lifetime="host-watcher",
                predecessor_stack_sha256=hashlib.sha256(expected).hexdigest())
