"""One real model exchange from an enrolled pinned interpreter through the installed proxy."""
import json
import os
import pwd
import subprocess
import sys
import time

sys.path.insert(0, "/nfshome/ambit-live-round1")
from src.ambit.isc_campaign_call_witness import BoundaryReceiver, RUNTIME, STORE
from src.ambit.isc_campaign_provider_proxy import ProviderProxy

client = """
import hashlib, json, socket, struct, sys
sys.stdin.buffer.read(1)
body = json.dumps(dict(model=sys.argv[2], temperature=1.0, top_p=1.0,
                       messages=[dict(role='user', content='Reply with the word ready.')],
                       max_tokens=256)).encode()
with socket.socket(socket.AF_UNIX) as sock:
    sock.settimeout(180)
    sock.connect(sys.argv[1])
    sock.sendall(struct.pack('!I',len(body))+body)
    stream=sock.makefile('rb')
    def frame():
        size, = struct.unpack('!I',stream.read(4))
        assert size <= 64 << 20
        data=stream.read(size)
        assert len(data)==size
        return data
    http, mime = json.loads(frame())
    response=frame()
    completed=json.loads(response) if http==200 else {}
    print(json.dumps(dict(request_sha256=hashlib.sha256(body).hexdigest(),
                          response_sha256=hashlib.sha256(response).hexdigest(), http=http,
                          bytes=len(response), model=completed.get('model'),
                          finish_reasons=[x.get('finish_reason') for x in completed.get('choices',[])])))
    assert http==200 and completed.get('choices')
"""
user = pwd.getpwnam("user_srishti")
trial = f"final-readiness-provider-{time.time_ns()}"
receiver = BoundaryReceiver(STORE / trial, trial, user.pw_uid)
proxy = ProviderProxy(receiver)
proc = subprocess.Popen([str(RUNTIME), "-IB", "-c", client, str(proxy.path), sys.argv[1]], stdin=subprocess.PIPE,
                        user=user.pw_uid, group=user.pw_gid, extra_groups=os.getgrouplist(user.pw_name,user.pw_gid),
                        cwd="/", env={"PATH":"/usr/bin:/bin"})
try:
    receiver.enroll(proc.pid)
    proxy.start()
    proc.communicate(b"x", timeout=190)
    assert proc.returncode == 0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait()
    proxy.close()
    receiver.close(proc.returncode)
