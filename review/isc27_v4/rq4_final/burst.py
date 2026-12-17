"""One thousand pinned, local Hermes calls within a single login trial scope."""
from cpu_record import counters, snapshot
import json
import os
from pathlib import Path
import resource
import sys
import time

def main(root):
    root=Path(root)
    sys.path.insert(0,"/nfshome/ambit-site-runtime/hermes/source")
    hermes=root/"hermes-config"
    hermes.mkdir()
    (hermes/"config.yaml").write_text(json.dumps({"terminal":{"backend":"local","cwd":str(root)}}))
    os.environ.update(HERMES_HOME=str(hermes),TERMINAL_ENV="local",TERMINAL_CWD=str(root))
    from burst_mix import commands
    import model_tools
    from tools import terminal_tool
    model_tools.get_tool_definitions(enabled_toolsets=["terminal"],quiet_mode=True)
    planned=commands(1000)
    for i,(category,_,_) in enumerate(planned):
        if category in ("ls","cat","grep"):
            (root/f"sample-{i:04d}.txt").write_text("AMBIT fixed command input\n")
    task="rq4-login"
    plan=terminal_tool._plan_execution("true",task_id=task,timeout=30,background=False,_host_local=False)
    if plan.env_type!="local":
        raise RuntimeError("unexpected Hermes backend")
    def cpu():
        return sum(resource.getrusage(k).ru_utime+resource.getrusage(k).ru_stime for k in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN))
    tag = "f23e2e" + root.name.split("-")[-2]
    cpu_start = snapshot(tag)
    used=cpu()
    start=time.monotonic_ns()
    rows=[]
    for i,(category, command, _) in enumerate(planned):
        before=time.monotonic_ns()
        reply=model_tools.handle_function_call("terminal",dict(command=command,timeout=30),task_id=task,session_id=task,api_request_id="rq4",tool_call_id=f"rq4-{i:04d}")
        ended=time.monotonic_ns()
        response=json.loads(reply) if isinstance(reply,str) else reply
        if response.get("exit_code")!=0:
            raise RuntimeError(f"call {i} ({category}) failed: {response}")
        rows.append(dict(index=i,category=category,ns=ended-before,exit_code=0))
    result=dict(workload="hermes",wall_ns=ended-start,driver_tree_cpu_seconds=cpu()-used,host=os.uname().nodename,backend="local",calls=rows,cpu=counters(cpu_start,snapshot(tag)))
    (root/"timing.json").write_text(json.dumps(result))

if __name__=="__main__":
    main(sys.argv[1])
