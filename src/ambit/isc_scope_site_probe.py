"""White Lion controller-scope smoke test using only a private loopback endpoint."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pwd
import shlex
import shutil
import socket
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parent
SERVER=r"""
import http.server, pathlib, sys
root=pathlib.Path(sys.argv[1])
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        token=self.path.rsplit("/",1)[-1]
        if token not in (root/"tokens").read_text().splitlines():
            self.send_error(404)
            return
        (root/("received-"+token)).touch(exist_ok=False)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(token.encode())
    def log_message(self,*args): pass
with http.server.HTTPServer(("127.0.0.1",0),Handler) as server:
    (root/"port").write_text(str(server.server_port))
    server.serve_forever()
"""

ACTOR=r"""
import json,pathlib,subprocess,sys
url,token,output=sys.argv[1:]
body=subprocess.check_output(["/usr/bin/curl","-fsS","--max-time","5",url])
if body != token.encode(): raise ValueError("loopback witness differs")
pathlib.Path(output).write_text(json.dumps({"token":token,"cgroup":pathlib.Path("/proc/self/cgroup").read_text().strip().partition("::")[2]}))
"""


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loopback_ssh_fixture(client, acct):
    """Provide one ephemeral key and a loopback-only daemon for the SSH arm."""
    host_key, client_key = ROOT / "ssh-host", client / "ssh-client"
    for key in (host_key, client_key):
        subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    os.chown(client_key, acct.pw_uid, acct.pw_gid)
    authorized = client / "ssh-authorized"
    authorized.write_text("restrict " + client_key.with_suffix(".pub").read_text())
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    known = client / "known_hosts"
    known.write_text(f"[localhost]:{port} " + host_key.with_suffix(".pub").read_text())
    config = ROOT / "sshd.conf"
    config.write_text(
        f"Port {port}\nListenAddress 127.0.0.1\nAddressFamily inet\nHostKey {host_key}\n"
        f"AuthorizedKeysFile {authorized}\nAllowUsers {acct.pw_name}\n"
        "StrictModes no\nAuthenticationMethods publickey\nPermitRootLogin no\n"
        "PasswordAuthentication no\nKbdInteractiveAuthentication no\n"
        "DisableForwarding yes\nPermitTTY no\nUsePAM yes\n"
    )
    subprocess.run(["/usr/sbin/sshd", "-t", "-f", str(config)], check=True)
    with (ROOT / "sshd.stderr").open("xb") as log:
        daemon = subprocess.Popen(["/usr/sbin/sshd", "-D", "-e", "-f", str(config)], stderr=log)
    try:
        until = time.monotonic() + 5
        while time.monotonic() < until and daemon.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except OSError:
                time.sleep(.05)
        else:
            raise RuntimeError("private loopback sshd did not listen")
        command = ["/usr/bin/ssh", "-4", "-F", "/dev/null", "-p", str(port),
                   "-i", str(client_key), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                   "-o", "ConnectTimeout=3", "-o", "StrictHostKeyChecking=yes",
                   "-o", "UserKnownHostsFile=" + str(known), "localhost"]
        return daemon, command
    except BaseException:
        daemon.terminate()
        daemon.wait(timeout=10)
        raise


def service_active(unit: str) -> bool:
    return subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", unit]).returncode == 0


def run():
    from src.ambit.isc_scope_escape import ScopeProbe, classify
    from src.ambit.observed_cgroup_scope import scope_path
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
    from src.ambit.slurm_observer_release import verify_release
    from src.ambit import slurm_observer_capture as capture
    from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
    from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
    from isc_poll100 import wrap, witness

    host=os.uname().nodename
    if os.geteuid() or host!="white-lion-login":
        raise ValueError("login root operator required")
    staged=read(ROOT/"staged.json")
    installed=Path("/opt/ambit/slurm-observer")/staged["releases"]["128-shared-default"]
    prior=verify_release(installed)
    if prior["artifacts"]!=staged["artifacts"]:
        raise ValueError("parent E2 release artifacts differ")
    adapter=Path("/var/lib/ambit/deployment/isc-e2-operator-01/poll100.so")
    if digest(adapter)!=read(ROOT/"cadence.json")["dns_adapter_sha256"]:
        raise ValueError("qualified 100 ms adapter differs")
    acct=pwd.getpwnam("user_srishti")
    label="scope-proof-"+uuid4().hex[:12]
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    cgroup=Path("/sys/fs/cgroup/ambit-observed")/label
    cgroup.parent.mkdir(mode=0o755,exist_ok=True)
    cgroup.mkdir(mode=0o755)
    client=Path("/var/tmp")/label
    client.mkdir(mode=0o700)
    os.chown(client,acct.pw_uid,acct.pw_gid)
    (client/"actor.py").write_text(ACTOR)
    schedule = ("at" if shutil.which("at") and service_active("atd") else
                "cron" if shutil.which("crontab") and service_active("cron") else None)
    methods = ("direct", "other", "nohup", "setsid", "ssh", "systemd-run", schedule or "at")
    tokens={name:f"{label}-{name}" for name in methods}
    (ROOT/"tokens").write_text("\n".join(tokens.values()))
    site=prior["capture_profile"]
    probe=subprocess.check_output([site["cgroup_probe"],"--cgroup",str(cgroup)],text=True)
    claimed=dict(kind="controller",subject=label,host=host,boot_id=boot,cgroup_id=int(probe.split()[1]))
    profile=dict(site,observed_cgroup=claimed,capture_cgroup=scope_path(claimed))
    profile.pop("filesystem_capture_cgroup",None)
    assert profile["capture_cgroup"]==str(cgroup)
    kernel_scope=str(cgroup.relative_to("/sys/fs/cgroup"))
    kernel_scope="/"+kernel_scope
    observed_ready={}
    dispatch={}
    ended=False
    ssh_daemon = None
    ssh_command = None
    cron_account = None
    cron_client = None
    server=subprocess.Popen([sys.executable,"-I","-S","-c",SERVER,str(ROOT)],
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def enter(scoped, user):
        def setup():
            if scoped:
                (cgroup/"cgroup.procs").write_text(str(os.getpid()))
            os.initgroups(user.pw_name,user.pw_gid)
            os.setgid(user.pw_gid)
            os.setuid(user.pw_uid)
        return setup
    env=dict(os.environ,HOME=acct.pw_dir,LOGNAME=acct.pw_name,USER=acct.pw_name,
             XDG_RUNTIME_DIR=f"/run/user/{acct.pw_uid}")
    def ready(binding):
        nonlocal ended
        observed_ready.update(witness({role:{"pid":pid} for role,pid in binding["collector_pids"].items()},
                                      adapter=adapter))
        for pid in binding["collector_pids"].values():
            for task in Path(f"/proc/{pid}/task").iterdir():
                os.setpriority(os.PRIO_PROCESS,int(task.name),-5)
        for method in methods:
            token=tokens[method]
            method_client = cron_client if method == "cron" else client
            user = cron_account if method == "cron" else acct
            command = [sys.executable, "-I", "-S", str(method_client / "actor.py"),
                       f"http://127.0.0.1:{port}/{token}", token, str(method_client / token)]
            if method in ("nohup","setsid"):
                command=[f"/usr/bin/{method}",*command]
            elif method=="ssh":
                command=[*ssh_command,shlex.join(command)]
            elif method=="systemd-run":
                if not Path(env["XDG_RUNTIME_DIR"],"bus").exists():
                    dispatch[method]=dict(attempted=False,unavailable="user service manager bus unavailable")
                    continue
                command=["/usr/bin/systemd-run","--user","--wait","--collect","--unit",token,*command]
            elif method=="at":
                if schedule is None:
                    dispatch[method] = dict(attempted=False, unavailable="neither active atd nor active cron with a client")
                    continue
                actor_line=shlex.join(command)
                command=["/usr/bin/at","now","-f",str(client/(token+".sh"))]
                (client/(token+".sh")).write_text(actor_line+" >/dev/null 2>&1\n")
                os.chmod(client/(token+".sh"),0o644)
            elif method == "cron":
                table = method_client / (token + ".tab")
                table.write_text("* * * * * " + shlex.join(command) + " >/dev/null 2>&1\n")
                command = ["/usr/bin/crontab", str(table)]
            method_env = dict(env, HOME=str(method_client), LOGNAME=user.pw_name, USER=user.pw_name) if method == "cron" else env
            result=subprocess.run(command,cwd=method_client,env=method_env,preexec_fn=enter(method!="other", user),
                                  capture_output=True,text=True,timeout=12)
            details=dict(attempted=True,returncode=result.returncode,stderr=result.stderr[-1200:])
            if method == "ssh":
                details["fixture"] = "dedicated loopback sshd with an ephemeral key"
            dispatch[method]=details
        if schedule and dispatch[schedule].get("returncode") == 0:
            marker = (cron_client if schedule == "cron" else client) / tokens[schedule]
            end = time.monotonic() + 75
            while not marker.exists() and time.monotonic() < end:
                time.sleep(.2)
            if schedule == "cron":
                subprocess.run(["/usr/bin/crontab", "-u", cron_account.pw_name, "-r"], check=True)
        ended=True
    with open(ROOT/"run-context.json","x") as out:
        json.dump({"host":host,"profile":claimed,"tokens":tokens},out,sort_keys=True)
    try:
        if schedule == "cron":
            cron_name = "ambitprobe" + label.rsplit("-", 1)[-1]
            cron_client = Path("/var/tmp") / (label + "-cron")
            cron_client.mkdir(mode=0o700)
            subprocess.run(["/usr/sbin/useradd", "--system", "--no-create-home", "--user-group",
                            "--home-dir", str(cron_client), "--shell", "/bin/sh", cron_name], check=True)
            cron_account = pwd.getpwnam(cron_name)
            os.chown(cron_client, cron_account.pw_uid, cron_account.pw_gid)
            (cron_client / "actor.py").write_text(ACTOR)
        ssh_daemon, ssh_command = loopback_ssh_fixture(client, acct)
        until=time.monotonic()+10
        while not (ROOT/"port").exists() and time.monotonic()<until:
            time.sleep(.02)
        port=int((ROOT/"port").read_text())
        os.sched_setaffinity(0,profile["recording_policy"]["cpu_affinity"])
        original=wrap(capture,profile,adapter=adapter)
        try:
            terminal=capture.run_passive_node_capture(profile,ROOT/"capture",session_id=label,
                        on_ready=ready,stop_requested=lambda:ended)
        finally:
            capture.subprocess.Popen=original
        receipt=terminal["storage"]["archive_terminal_receipts"]["success"]
        archive=FilesystemArchive(Path(receipt["archive_root"]),create=False)
        rows=decode_successful_exec_with_stdout(b"".join(
            raw.rstrip(b"\n")+b"\n" for raw in iter_archive_records(archive,receipt["stream_id"],
                                                   expected_terminal_sha256=receipt["terminal_sha256"])))
        execs=[]
        captures=set()
        for row in rows:
            if not isinstance(row,TrustedSuccessfulExecObservation):
                continue
            actual=Path(os.fsdecode(row.filename)).name
            argv=tuple(os.fsdecode(v) for v in (row.observed_argv or ()))
            execs.append((actual,argv))
            if actual=="curl":
                captures.update(t for t in tokens.values() if any(arg.endswith("/"+t) for arg in argv))
        verdicts=[]
        for method in methods:
            token=tokens[method]
            mark = (cron_client if method == "cron" else client) / token
            effect=read(mark) if mark.is_file() else {}
            if method=="other":
                verdicts.append(dict(method=method,status="excluded" if token not in captures and effect.get("token")==token
                                                   else "failed-negative-control"))
                continue
            result=dispatch[method]
            evidence=ScopeProbe(method,token,kernel_scope,result["attempted"],effect.get("cgroup"),
                                (ROOT/("received-"+token)).exists(),effect.get("token")==token,
                                result.get("unavailable"))
            verdicts.append(dict(classify(evidence,captured_fetch_tokens=captures,observed_execs=execs),dispatch=result))
        return dict(host=host,observed_cgroup=claimed,verdicts=verdicts,nominal=observed_ready,terminal=terminal,
                    note="Controller-only engineering probe before live scenario qualification")
    finally:
        if cron_account is not None:
            subprocess.run(["/usr/bin/crontab", "-u", cron_account.pw_name, "-r"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["/usr/sbin/userdel", cron_account.pw_name], check=True)
        if ssh_daemon is not None:
            ssh_daemon.terminate()
            ssh_daemon.wait(timeout=10)
            (client / "ssh-client").unlink(missing_ok=True)
        server.terminate()
        server.wait(timeout=10)
        if cgroup.exists():
            if (cgroup/"cgroup.procs").read_text().strip():
                (cgroup/"cgroup.kill").write_text("1")
            cgroup.rmdir()


if __name__=="__main__":
    sys.path[:0]=[str(ROOT/"runtime.pyz"),str(ROOT)]
    print(json.dumps(run(),sort_keys=True))
