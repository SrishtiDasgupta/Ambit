"""Bind the common ownership collector's output to one receiver window and transport."""
import hashlib
import json
from pathlib import Path
import socket
import sys
import tarfile

from src.ambit.isc_campaign_call_witness import private_path
from src.ambit.isc_launcher_evidence import collect

tag, slot = sys.argv[1:]
host = socket.gethostname()
root = Path("/nfshome/ambit-round1-sealed")/slot
archive = root/(host+"-evidence.tar.gz")
journal = Path("/var/lib/ambit-final-freeze/journals")/(tag+".jsonl")
window_path = journal.with_suffix(".window.json")
private_path(window_path)
window = json.loads(window_path.read_bytes())
if window["tag"] != tag:
    raise ValueError("Receiver trial mismatch")
pre = None
if "prefix_sha256" in window:
    prefix_path = journal.with_suffix(".prefix.json")
    private_path(prefix_path)
    raw = prefix_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != window["prefix_sha256"]:
        raise ValueError("Pre-trial prefix catalog digest mismatch")
    pre = json.loads(raw)
    if (pre["host"], pre["tag"]) != (host, tag):
        raise ValueError("Pre-trial catalog scope mismatch")
    raw_path = root/"operator"/(host+".prefix.json")
    private_path(raw_path.parent)
    if raw_path.exists():
        private_path(raw_path)
        if raw_path.read_bytes() != raw:
            raise ValueError("Sealed pre-trial catalog changed")
    else:
        with raw_path.open("xb") as file:
            file.write(raw)
        raw_path.chmod(0o400)
project = Path("/nfshome/ambit-projects")/slot/"project"
if pre is None:
    result = collect(archive, journal, project)
else:
    from src.ambit.isc_site_prefix import prefix_roots, project_catalog
    result = collect(archive, journal, project, pretrial=pre)
    current = result["inventories"][-1]
    result["inventories"].append(project_catalog(pre, current["objects"], prefix_roots(),
                                                tag, host, result["boot"]))
    if "writable_inventory" in pre and host == "white-lion-login":
        scan_path = journal.with_suffix(".namespace.scan")
        if scan_path.exists():
            private_path(scan_path)
            scan = json.loads(scan_path.read_bytes())
            if (scan["tag"], scan["slot"], scan["host"], scan["boot"]) != (tag, slot, host, result["boot"]):
                raise ValueError("Supervisor inventory scope mismatch")
            result["inventories"].append(dict(host=host,boot=result["boot"],objects={},writable_inventory=scan))
if result["receipt_sha256"] is None:
    raise ValueError("Missing receiver journal")
with tarfile.open(archive) as transport:
    scopes = [n.removesuffix("replay/success/events.jsonl").rstrip("/") for n in transport.getnames()
              if n.endswith("replay/success/events.jsonl") and not n.startswith("harness/")]
result.update(tag=tag,window=window,scopes=scopes)
out = root/"operator"/(host+".json")
raw = json.dumps(result,sort_keys=True).encode()
private_path(out.parent)
if out.exists():
    private_path(out)
    if out.read_bytes() != raw:
        raise ValueError("Host catalog changed")
else:
    with out.open("xb") as stream:
        stream.write(raw)
    out.chmod(0o400)
