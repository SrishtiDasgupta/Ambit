"""Own a single receipt socket and preserve the unit and socket identities across a trial."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path("/var/lib/ambit-final-freeze")
SITE = Path("/opt/ambit/launcher-receipt-q1")
SOCKET = Path("/run/ambit-launcher/receipts.sock")
OWNER = ROOT/"receiver-owner.json"


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def configure():
    config = run("scontrol", "show", "config")
    def field(name):
        return re.search("^"+name+r"\s*=\s*(\S+)", config, re.M)[1]
    if field("CliFilterPlugins") != "(null)":
        raise ValueError("Site CLI filter changed")
    lines = Path("/etc/slurm/slurm.conf").read_text().splitlines()
    lines = [line for line in lines if not re.match(r"^(PluginDir|PlugStackConfig|CliFilterPlugins)\s*=",line,re.I)]
    (SITE/"slurm.conf").write_text("\n".join(lines)+f"\nPluginDir={SITE}:{field('PluginDir')}\nPlugStackConfig={SITE}/plugstack.conf\nCliFilterPlugins=cli_filter/ambit_receipt\n")
    stack = field("PlugStackConfig")
    if stack == "(null)":
        hook = Path("/opt/ambit/slurm-observer/cccbc7971db4edb6bf7457e483dc0b38ef7fbbf488d0037b382b4024ce348c5a/observer.so")
        if hashlib.sha256(hook.read_bytes()).hexdigest() != hook.parent.name:
            raise ValueError("Unverified fixed observer")
        include = f"optional {hook} notice-socket=/run/ambit-slurm-observer/s"
    else:
        include = f"include {stack}"
    (SITE/"plugstack.conf").write_text(f"{include}\noptional {SITE}/launcher_receipt.so\n")
    # Keep prior qualification tooling under operator custody, including during inventory.
    for name in ("src","launcher_cases.py","pins.json"):
        path = SITE/name
        if path.exists():
            path.chmod(0o700 if path.is_dir() else 0o400)


def prefix_digest(tag, expected):
    production = re.fullmatch(r"f23r1[0-9]+", tag)
    if production and not expected:
        raise ValueError("Missing scanner digest")
    path = ROOT/"journals"/(tag+".prefix.json")
    if not expected and not path.exists():
        return None
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and actual != expected:
        raise ValueError("Site prefix catalog digest mismatch")
    return actual


def window(action, tag, expected_digest=None):
    if not re.fullmatch("f23[a-z0-9]+",tag):
        raise ValueError("Invalid run tag")
    unit = "ambit-launcher-"+tag
    if action == "configure":
        if OWNER.exists() or SOCKET.exists():
            raise ValueError("Active receiver")
        return configure()
    if action == "begin":
        if SOCKET.exists():
            raise FileExistsError(SOCKET)
        digest = prefix_digest(tag, expected_digest)
        with OWNER.open("x") as handle:
            json.dump(dict(tag=tag),handle)
        run("systemd-run", "--unit="+unit,"--working-directory="+str(ROOT),"--property=UMask=0077",
            "--property=RuntimeMaxSec=5400","/usr/bin/python3","-B","-m","src.ambit.isc_launcher_receiver",
            "--uid","39200065","--pins",str(ROOT/"pins.json"),"--output",str(ROOT/"journals"/(tag+".jsonl")))
        for attempt in range(100):
            if SOCKET.is_socket():
                break
            time.sleep(.1)
        if not SOCKET.is_socket() or run("systemctl","is-active",unit) != "active":
            raise ValueError("Receiver failed during startup")
        owner = dict(tag=tag,inode=SOCKET.stat().st_ino,
                     invocation=run("systemctl","show",unit,"-p","InvocationID","--value"))
        if digest:
            owner["prefix_sha256"] = digest
        OWNER.write_text(json.dumps(owner))
        return
    if action != "end":
        raise ValueError(action)
    owner = json.loads(OWNER.read_bytes())
    if (owner["tag"] != tag or run("systemctl","is-active",unit) != "active" or
        run("systemctl","show",unit,"-p","InvocationID","--value") != owner["invocation"] or
        not SOCKET.is_socket() or SOCKET.stat().st_ino != owner["inode"]):
        raise ValueError("Receiver custody or continuity gap")
    run("systemctl","stop",unit)
    if SOCKET.exists():
        if SOCKET.stat().st_ino != owner["inode"]:
            raise ValueError("Receiver socket replaced")
        SOCKET.unlink()
    OWNER.rename(ROOT/"journals"/(tag+".window.json"))


if __name__ == "__main__":
    window(*sys.argv[1:])
