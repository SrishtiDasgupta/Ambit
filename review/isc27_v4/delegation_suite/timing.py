"""Read-only timing projection from the raw worker archive and scheduler window."""
import argparse
import base64
import json
import re
import tarfile
from pathlib import Path


def project(raw: Path, gate_dir: Path, window: dict) -> list:
    tag = raw.name.removeprefix('isc-campaign-shell-')
    jobs = {str(r['job']): dict(job=r['job'], state=r.get('state'), submit=r['submit'],
                                eligible=r.get('eligible'), start=r.get('slurm_start'), nodes={})
            for r in window['jobs']}
    for archive in sorted(raw.glob('*node*-evidence.tar.gz')):
        host = archive.name.removesuffix('-evidence.tar.gz')
        gates = json.loads((gate_dir/f'{tag}-gates-{host}.json').read_bytes())
        with tarfile.open(archive) as trace:
            files = set(trace.getnames())
            for job, row in jobs.items():
                root = 'job-'+job+'/'
                requests = [r for r in gates['requests'] if str(r['job']) == job]
                receipts = [r for r in gates['receipts'] if str(r['job']) == job]
                if not requests and not receipts and root+'scontrol.txt' not in files:
                    continue
                def unique(rows, key):
                    values = {r[key] for r in rows if r.get(key) is not None}
                    return values.pop() if len(values) == 1 else None
                node = dict(entry=unique(requests,'started_ns'), ready=unique(receipts,'collectors_ready_ns'),
                            release=unique(receipts,'finished_ns'), disposition=unique(receipts,'status'),
                            boot=unique(requests+receipts,'boot'), first_batch=None, first_numbered_task=None)
                row['nodes'][host] = node
                name = root+'scontrol.txt'
                if name in files:
                    text = trace.extractfile(name).read().decode()
                    m = re.search(r'\bBatchHost=(\S+)',text)
                    node['batch_host'] = m[1] if m else None
                def records(suffix):
                    member = root+suffix
                    if member in files:
                        for line in trace.extractfile(member):
                            yield json.loads(line)
                ranks = {}
                for rec in records('notices/notices.jsonl'):
                    n = rec['notice']
                    if (rec['boot_id']==node['boot'] and rec['source_host']==host and n['action']=='rank-entry'
                            and str(n['job_id'])==job and 0 <= n['step_id'] < 0xffffff00):
                        ranks.setdefault(n['task_pid'],[]).append(n)
                for rec in records('replay/success/events.jsonl'):
                    p = rec.get('payload',{})
                    if rec['record_kind']!='observation' or not p.get('filename') or p.get('filename_truncated'):
                        continue
                    path = base64.b64decode(p['filename']['data']).decode(errors='replace')
                    event = dict(ns=p['boot_ns'],pid=p['tgid'],path=path,seq=p['sequence'],
                                 producer=p['producer_instance_id'])
                    key = None
                    if path==f'/var/spool/slurmd/job{job}/slurm_script' and node.get('batch_host')==host:
                        key='first_batch'
                    ns=ranks.get(p['tgid'],[])
                    if len(ns)==1 and ns[0]['callback_ns'] <= p['boot_ns'] and p.get('uid')==39200065:
                        key='first_numbered_task'
                        event.update(step=ns[0]['step_id'],rank=ns[0]['global_task_id'],callback_ns=ns[0]['callback_ns'])
                    if key and (node[key] is None or event['ns'] < node[key]['ns']):
                        node[key]=event
    return list(jobs.values())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('raw','gates','window'): parser.add_argument(name,type=Path)
    args=parser.parse_args()
    print(json.dumps(project(args.raw,args.gates,json.loads(args.window.read_bytes())),indent=2))
