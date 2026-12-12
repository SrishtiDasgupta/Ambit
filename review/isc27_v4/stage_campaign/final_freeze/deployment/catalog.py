"""Bind the common ownership collector's output to one receiver window and transport."""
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
result = collect(archive, journal, Path("/nfshome/ambit-projects")/slot/"project")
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
