"""Independent scripted caller log. This path does not import AMBIT's attribution code."""
import json
import os
from pathlib import Path
import socket
import time

def wrap(invoke, path):
    f=path.open('x')
    def stamp(kind,call,payload):
        event=dict(kind=kind,call=call,pid=os.getpid(),host=socket.gethostname(),
                   boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                   boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),payload=payload)
        f.write(json.dumps(event)+'\n');f.flush();os.fsync(f.fileno())
    def execute(tool,args,**metadata):
        call=metadata['tool_call_id']
        stamp('script-dispatch',call,dict(tool=tool))
        result=invoke(tool,args,**metadata)
        response=json.loads(result) if isinstance(result,str) else result
        stamp('script-return',call,response)
        return result
    return execute,f
