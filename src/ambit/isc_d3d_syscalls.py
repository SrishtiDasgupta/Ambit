"""Count raw syscall-entry types for the two fixed NOAA rank lifetimes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import tempfile
import sys
import time

BOOT=Path("/proc/sys/kernel/random/boot_id")
CASE=Path("/nfshome/user_srishti/ambit-stage-e2-d31-runs/pilot-d3d-syscall")
PERF="/usr/bin/perf"
EVENTS="raw_syscalls:sys_enter,syscalls:sys_enter_*,page-faults,minor-faults,major-faults"


def perf_counts(text):
    counters={}
    for line in text.splitlines():
        fields=line.split("|")
        if len(fields)<5 or not fields[2].startswith(("syscalls:", "raw_syscalls:", "page-faults",
                                                      "minor-faults","major-faults")):
            continue
        name=fields[2]
        if name in counters:
            raise ValueError(f"duplicate perf counter {name}")
        counters[name]=dict(count=int(fields[0]) if fields[0].isdigit() else None,
                            running_percent=float(fields[4]) if fields[4] else None)
    return counters


def snapshot(pid):
    proc=Path("/proc")/str(pid)
    stat=(proc/"stat").read_text().rsplit(") ",1)[1].split()
    return dict(start_ticks=int(stat[19]),minor=int(stat[7]),major=int(stat[9]),
                tids=sorted(int(p.name) for p in (proc/"task").iterdir()))


def wait_document(path, start, timeout):
    while time.monotonic()-start < timeout:
        try:
            return json.loads(path.read_bytes())
        except (FileNotFoundError,json.JSONDecodeError):
            time.sleep(.025)
    raise TimeoutError(f"{path.name} did not arrive")


def read_rank(work, rank):
    begin=wait_document(work/f"science-begin-{rank}.json", time.monotonic(),600)
    proc=begin["process"]
    pid=proc["pid"]
    if begin["rank"]!=rank or begin["host"]!=os.uname().nodename or begin["boot"]!=BOOT.read_text().strip():
        raise ValueError("rank start belongs to a different guest or boot")
    before=snapshot(pid)
    if before["start_ticks"]!=proc["start_ticks"]:
        raise ValueError("rank PID was reused before reading")
    latest=before
    seen=set(before["tids"])
    with tempfile.TemporaryDirectory(prefix="ambit-d3d-perf-") as directory:
        output=Path(directory)/"perf.txt"
        errors=Path(directory)/"stderr"
        with errors.open("wb") as error_file:
            sample_start=time.monotonic_ns()
            monitor=subprocess.Popen([PERF,"stat","--no-big-num","-x","|","-o",str(output),
                                     "-e",EVENTS,"-p",str(pid)],stderr=error_file)
        try:
            end=time.monotonic()+360
            while time.monotonic()<end:
                try:
                    finished=json.loads((work/f"science-{rank}.json").read_bytes())
                except (FileNotFoundError,json.JSONDecodeError):
                    finished=None
                try:
                    sample=snapshot(pid)
                    if sample["start_ticks"]!=before["start_ticks"]:
                        if finished is None:
                            raise ValueError("rank PID reused before its finish witness")
                    else:
                        latest=sample
                        seen.update(sample["tids"])
                except (ProcessLookupError,FileNotFoundError):
                    pass
                if finished is not None:
                    break
                if monitor.poll() is not None:
                    raise ValueError(f"perf exited during measurement: {errors.read_text()}")
                time.sleep(.025)
            else:
                raise TimeoutError("rank did not finish during syscall diagnostic")
            stopped=time.monotonic_ns()
        finally:
            if monitor.poll() is None:
                monitor.send_signal(signal.SIGINT)
            monitor.wait(timeout=10)
        raw=output.read_text()
        stderr=errors.read_text()
    if (finished["job"],finished["rank"],finished["body_start_ns"])!=(begin["job"],rank,begin["body_start_ns"]):
        raise ValueError("rank finish disagrees with start")
    counters=perf_counts(raw)
    required=("raw_syscalls:sys_enter","page-faults","minor-faults","major-faults")
    if any(counters.get(name,{}).get("count") is None for name in required) or "Permission" in stderr:
        raise ValueError(f"perf counters unavailable: {raw[-300:]} {stderr}")
    elapsed=(stopped-sample_start)/1e9
    syscalls=[dict(name=name.removeprefix("syscalls:sys_enter_"),count=value["count"],
                   running_percent=value["running_percent"],per_second=value["count"]/elapsed
                   if value["count"] is not None else None)
              for name,value in counters.items() if name.startswith("syscalls:sys_enter_")]
    return dict(rank=rank,job=begin["job"],pid=pid,boot=begin["boot"],process_start_ticks=before["start_ticks"],
                tracing_start_ns=sample_start,tracing_stop_ns=stopped,body_start_ns=begin["body_start_ns"],
                body_end_ns=finished["body_end_ns"],sample_seconds=elapsed,trace_tids=before["tids"],
                observed_tids=sorted(seen),thread_count=len(before["tids"]),threads_stable=seen==set(before["tids"]),
                minor_faults=counters["minor-faults"]["count"],major_faults=counters["major-faults"]["count"],
                page_faults=counters["page-faults"]["count"],
                procfs_minor_sample_delta=latest["minor"]-before["minor"],procfs_major_sample_delta=latest["major"]-before["major"],
                raw_entries=counters["raw_syscalls:sys_enter"]["count"],syscalls=syscalls,
                perf_stat=raw,perf_stderr=stderr)


def check():
    control=subprocess.run([PERF,"stat","--no-big-num","-x","|","-e",EVENTS,"--",
       "/usr/bin/python3.10","-c","import ctypes; f=ctypes.CDLL(None).syscall; [f(39) for _ in range(10)]"],
       check=True,capture_output=True,text=True,timeout=30)
    counters=perf_counts(control.stderr)
    if (counters.get("syscalls:sys_enter_getpid",{}).get("count",0)<10 or
            not counters.get("raw_syscalls:sys_enter",{}).get("count") or
            not counters.get("page-faults",{}).get("count")):
        raise ValueError("known syscall and fault counters did not qualify")
    return control.stderr


if __name__=="__main__":
    if os.uname().nodename!="white-lion-node2" or os.geteuid():
        raise ValueError("invalid diagnostic host or operator")
    _,hard=resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE,(hard,hard))
    if len(sys.argv)>1 and sys.argv[1]=="check":
        print(json.dumps({"check":check()}))
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda rank:read_rank(CASE/"route/work",rank),range(2)))
        print(json.dumps({"host":os.uname().nodename,"ranks":rows}))
