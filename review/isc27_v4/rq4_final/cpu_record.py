"""Read-only cgroup and process CPU snapshots bracketing the payload clock."""
import os
from pathlib import Path
import re
import time

PROC = Path("/proc")
CG = Path("/sys/fs/cgroup")

def membership(pid):
    for line in (PROC / str(pid) / "cgroup").read_text().splitlines():
        if line.startswith("0::/"):
            return line[3:]
    raise ValueError("unified cgroup missing")

def stat(pid):
    # The comm field can contain both spaces and parentheses.
    fields = (PROC / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
    return dict(parent=int(fields[1]), ticks=int(fields[11])+int(fields[12]),
                start_ticks=int(fields[19]), nice=int(fields[16]))

def snapshot(tag, job=None):
    rows = {}
    groups = {}
    errors = []
    def group(name):
        if name not in groups:
            path = CG / name.lstrip("/")
            try:
                groups[name] = dict(inode=path.stat().st_ino,
                    cpu_stat={key:int(value) for key,value in
                              (line.split() for line in (path/"cpu.stat").read_text().splitlines())})
            except (OSError,ValueError) as exc:
                errors.append(str(exc))
        return name
    start = time.monotonic_ns()
    name = Path(membership("self"))
    if job is not None:
        name = next(p for p in (name,*name.parents) if p.name == "job_"+job)
    workload_group = group(str(name))
    operator = f"/var/tmp/isc-campaign-shell-{tag}/operator.py".encode()
    tree = {}
    roots = set()
    for pid_file in PROC.glob("[0-9]*/stat"):
        pid = int(pid_file.parent.name)
        try:
            proc = stat(pid)
            tree[pid] = proc
            if pid_file.parent.stat().st_uid == 0:
                argv = (pid_file.parent/"cmdline").read_bytes().split(b"\0")
                if operator in argv:
                    roots.add(pid)
        except (FileNotFoundError,ProcessLookupError):
            continue
        except PermissionError:
            continue
    for pid, proc in tree.items():
        parent = pid
        while parent in tree and parent not in roots:
            parent = tree[parent]["parent"]
        if parent not in roots:
            continue
        path = PROC / str(pid)
        try:
            # Exclude Hermes and other payload descendants from observer totals.
            if path.stat().st_uid != 0:
                continue
            args = (path/"cmdline").read_bytes().decode(errors="replace").split("\0")
            if stat(pid)["start_ticks"] != proc["start_ticks"]:
                continue
            exe = Path(args[0]).name
            cmd = " ".join(args)
            role = ("storage" if "src.ambit.observer_delivery_worker" in cmd else
                    "reader" if "src.ambit.observer_recording_worker" in cmd else
                    "collector" if "collector" in exe else "observer")
            rows[str(pid)] = dict(proc, role=role, executable=exe, cgroup=group(membership(pid)),
                                  affinity=sorted(os.sched_getaffinity(pid)))
        except (OSError,ValueError) as exc:
            errors.append(str(exc))
    # Enumerate the entire scope, including descendants unrelated to the operator.
    scopes = {}
    for group_name in {p["cgroup"] for p in rows.values()}:
        root = CG / group_name.lstrip("/")
        members = {}
        complete = True
        try:
            for procs in [root / "cgroup.procs", *root.glob("**/*/cgroup.procs")]:
                for pid in procs.read_text().split():
                    data = rows.get(pid)
                    current = stat(pid)["start_ticks"]
                    members[pid] = dict(tracked=bool(data and current == data["start_ticks"]),
                                        start_ticks=current, comm=(PROC/pid/"comm").read_text().strip())
        except (OSError,ValueError):
            complete = False
        scopes[group_name] = dict(complete=complete,members=members)
    return dict(scope_members=scopes,clock="monotonic_ns", start_ns=start,end_ns=time.monotonic_ns(),
                workload_cgroup=workload_group,groups=groups,processes=rows,
                ticks_per_second=os.sysconf("SC_CLK_TCK"),errors=errors)

def counters(before, after):
    group_delta = {}
    for path, end in after["groups"].items():
        old = before["groups"].get(path)
        if old and old["inode"] == end["inode"]:
            group_delta[path] = (end["cpu_stat"]["usage_usec"]-old["cpu_stat"]["usage_usec"])/1e6
    components = {}
    missing = []
    for pid in before["processes"].keys() | after["processes"].keys():
        a = before["processes"].get(pid)
        b = after["processes"].get(pid)
        if not a or not b or a["start_ticks"] != b["start_ticks"] or a["role"] != b["role"]:
            missing.append(pid)
            continue
        role = a["role"]
        components[role] = components.get(role,0)+(b["ticks"]-a["ticks"])/before["ticks_per_second"]
    return dict(start=before,end=after,cgroup_cpu_seconds=group_delta,
                matched_process_cpu_seconds=components,unmatched_pids=sorted(missing),
                component_basis="Matched PID and start ticks. A shared cgroup is counted once; its total includes all members.")
