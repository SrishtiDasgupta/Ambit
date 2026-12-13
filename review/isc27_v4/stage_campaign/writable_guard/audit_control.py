"""Summarize guard evidence from a sealed qualification without exporting environment values."""
import hashlib
import json
from pathlib import Path
import sys
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.isc_launcher_replay import generations
from src.ambit.isc_launcher_guard import generation_guard, merge_inventories
from src.ambit.isc_campaign_v4_normalize import normalize, scheduler_inventory

root = Path('/nfshome/ambit-round1-sealed')/sys.argv[1]
def read(name):
    return json.loads((root/name).read_bytes())

manifest = read("manifest.json")
sidecar = read("operator/launcher-evidence.json")
catalogs = merge_inventories(sidecar["inventories"])
jobs,snapshots = scheduler_inventory(root, manifest)
out = []
for ar in manifest["archives"]:
    if ar["host"] != "white-lion-login":
        continue
    replay = read_transport(root/ar["path"], expected_host=ar["host"],expected_job=ar["job"],
                            expected_transport_sha256=ar["sha256"],directory=ar.get("directory",""))
    for image in generations(replay):
        matches = {(s["command"], s["workdir"]) for job in image["prints"] for s,_ in snapshots.get(job,[])
                   if (s["host"],s["alloc_sid"],s["uid"])==(image["host"],image["sid"],image["uid"])}
        if len(matches)==1:
            image["script_snapshot"] = matches.pop()
        guard = generation_guard(image,catalogs,writable_guard=True)
        bad = set(guard["unknown_ordinals"] + guard["outside_ordinals"])
        keep = [o for o in image["opens"] if o["ordinal"] in bad or
                (o.get("path") or "").endswith(("stub-resolv.conf","run.sh","/lib.so","loader-control/slurm.conf"))]
        out.append(dict(pid=image["pid"],exe=image["filename"],prints=image["prints"],complete=image["complete"],
                        exit=image["exit_sequence"],guard=guard,opens=keep))
reader = normalize(root, manifest, operator_journal=Path("/var/lib/ambit-call-boundaries")/root.name/"events.jsonl")
print(json.dumps(dict(manifest_sha256=hashlib.sha256((root/"manifest.json").read_bytes()).hexdigest(),source_failures=reader.get("source_failures"),
                      launchers=out,bindings=reader["bindings"],
                      scopes=[dict(host=h,ns=s["mount_ns"],roots=len(s["roots"]),opaque=len(s["unresolved"]))
                              for (h,b),c in catalogs.items() for s in c.get("writable_inventories",[])],
                      job_states=[{k:j.get(k) for k in ("job","state","exit_code")} for j in jobs]), sort_keys=True))
