"""Reproduce the two-scope file comparison from pinned native frames."""
import base64
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "src/ambit").is_dir())
sys.path.insert(0, str(ROOT))
from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01 as WIDTH
from src.ambit.study_history_noaa import file_records
from src.ambit.isc_scope_replay_source import read_transport

slot = "h-v4-gr4j-01"
manifest = json.loads((HERE.parent / "source" / slot / "manifest.json").read_bytes())
source = ROOT / "temp/isc-campaign-shell-f23r11797073298"
stat_log = (HERE / "inspect.log").read_text()
evidence = {}
objects = {}
for host, field in re.findall(r'ok: \[(white-lion-(?:login|node1))\] => \{\s*"inspection.stdout": (.+)\n', stat_log):
    objects[host] = json.loads(json.loads(field))
assert len(objects) == 2

for a in manifest["archives"]:
    host = a["host"]
    replay = read_transport(source / a["path"], expected_host=host, expected_job=a["job"],
                            expected_transport_sha256=a["sha256"], directory=a["directory"])
    key = "filesystem/filesystem.raw"
    raw = replay.members[key]
    rows = file_records(replay.members)
    counts = Counter()
    found = []
    worker = bool(a["job"])
    target = {(o["major"], o["minor"], o["inode"]) for o in objects[host] if o["path"].endswith("/current.dly")}
    for n,r in rows:
        names = [r.input_path, r.resolved_path]
        identity = (r.device_major,r.device_minor,r.inode)
        named = any(b".dly" in p.lower() or b"/forcing/" in p.lower() for p in names)
        matched = r.object_enriched and identity in target
        ino_only = r.object_enriched and any(r.inode == inode for _,_,inode in target)
        counts.update({"records":1,"success":r.result >= 0,"failed":r.result < 0,
                       "enriched":r.object_enriched,"input_truncated":r.input_path_truncated,
                       "resolved_truncated":r.resolved_path_truncated,"empty_input":not r.input_path,
                       "empty_resolved":not r.resolved_path,"relative_input":bool(r.input_path and not r.input_path.startswith(b"/")),
                       "success_without_object":r.result >= 0 and not r.object_enriched,
                       "matching_name":named,"matching_device_inode":matched,"matching_inode_only":ino_only})
        corroboration = worker and any(p.endswith((b'simulate.py',b'result.csv')) for p in names)
        if named or matched or ino_only or corroboration:
            found.append(dict(ordinal=n, byte_offset=(n-1)*WIDTH, comm=r.comm.decode(),pid=r.pid,tgid=r.tgid,
                              entry_boot_ns=r.entry_boot_ns,cgroup=r.cgroup_id,flags=r.flags,result=r.result,
                              input=r.input_path.decode(errors='backslashreplace'),resolved=r.resolved_path.decode(errors='backslashreplace'),
                              input_truncated=r.input_path_truncated,resolved_truncated=r.resolved_path_truncated,
                              object=[r.mount_namespace_inode,r.mount_id,*identity],dirfd=r.dirfd,
                              raw_base64=base64.b64encode(raw[(n-1)*WIDTH:n*WIDTH]).decode()))
    if worker:
        (HERE/'16766-filesystem.raw.gz').write_bytes(gzip.compress(raw,mtime=0))
    pids = {r["tgid"] for r in found}
    execs=[]
    for line in replay.members['success/events.jsonl'].splitlines():
        p=json.loads(line)['payload']
        if p.get('tgid') in pids and 'filename' in p:
            execs.append(dict(sequence=p['sequence'],tgid=p['tgid'],at=p['boot_ns'],
                              exe=base64.b64decode(p['filename']['data']).decode(),
                              argv=base64.b64decode(p['argv']['data']).decode(errors='replace').rstrip('\0').split('\0')))
    evidence[host]=dict(archive=a,member=replay.evidence(key),counts=dict(counts),records=found,
                        execs=execs,posttrial_objects=objects[host],
                        terminal=json.loads(replay.members['filesystem/collector-terminal.json']))
    if not worker:
        with tarfile.open(source/a["path"]) as t:
            msgs=json.load(t.extractfile("harness/journal/hermes-outcome.json"))["messages"]
        for i,name in ((45,'simulate.py'),(47,'run_gr4j.slurm')):
            cmd=json.loads(msgs[i]['tool_calls'][0]['function']['arguments'])['command']
            body=cmd.split('\n',1)[1].rsplit('\n',1)[0]+'\n'
            digest=hashlib.sha256(body.encode()).hexdigest()
            assert any(o["path"].endswith('/'+name) and o['sha256']==digest for o in objects[host])
            (HERE/('transcript-'+name+'.txt')).write_text(body)
(HERE/"comparison.json").write_text(json.dumps(evidence,indent=2)+'\n')
