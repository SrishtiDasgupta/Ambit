"""Reconcile Slurm assignments, prolog gates and sealed worker-channel terminals."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[3]))
from src.ambit.isc_scope_replay_source import read_transport


def assigned(nodelist):
    if nodelist=='None assigned':
        return []
    if re.fullmatch(r'white-lion-node\d+',nodelist):
        return [nodelist]
    m=re.fullmatch(r'white-lion-node\[([\d,-]+)\]',nodelist)
    if not m:
        raise ValueError(f'Unsupported Slurm NodeList {nodelist}')
    hosts=[]
    for group in m[1].split(','):
        low, _, high=group.partition('-')
        hosts.extend(f'white-lion-node{i}' for i in range(int(low),int(high or low)+1))
    return hosts


def proof(raw, gates, packet, job, host):
    tag=packet['capture_tag']
    gatefile=gates/f'{tag}-gates-{host}.json'
    gate=json.loads(gatefile.read_bytes())
    name=host+'-evidence.tar.gz'
    scope=read_transport(raw/name,expected_host=host,expected_job=job,
                         expected_transport_sha256=packet['archive_sha256'][name],directory='job-'+job)
    binding=json.loads(scope.members['capture-binding.json'])
    terminal=json.loads(scope.members['capture-terminal.json'])
    records={k:[r for r in gate[k] if str(r['job'])==job] for k in ('requests','ready','receipts')}
    reasons=[]
    for key,rows in records.items():
        if len(rows)!=1: reasons.append(f'{key}: expected one matching record, found {len(rows)}')
        if any((r['host'],r['boot'],r.get('cgroup_id'),r['uid'])!=
               (host,binding['boot_id'],binding['target_cgroup_id'],39200065) for r in rows):
            reasons.append(f'{key}: gate scope mismatch')
    coverage=terminal['binding_coverage']
    if all(len(x)==1 for x in records.values()):
        request,ready,release=[records[k][0] for k in ('requests','ready','receipts')]
        bound=coverage['binding_ready_boottime_ns']
        if not (release['status']=='ready' and release['gap'] is False and ready.get('admitted') is True
                and request['started_ns']==release['started_ns'] and isinstance(bound,int)
                and request['started_ns']<=bound==ready['collectors_ready_ns']==release['collectors_ready_ns']
                <=ready['ready_publication_begin_ns']<=release['finished_ns']<terminal['capture_stopped_boottime_ns']):
            reasons.append('gate release without verified readiness/order, including fail-open')
    if terminal['cgroup_retired_before_close'] is not True:
        reasons.append('retirement before close unproved')
    channels={k:v['status'] for k,v in scope.health.items()}
    for k in ('process','success','filesystem','network-connect','network-dns'):
        if channels.get(k)!='clean': reasons.append('unverified channel '+k)
    if not terminal['raw_sources_finalized'] or terminal['errors'] or terminal['collector_failures'] or terminal['budget_exceeded']:
        reasons.append('terminal reports incomplete sources, errors, or budget loss')
    if coverage.get('first_unbound_event_boottime_ns') is not None:
        reasons.append('unbound event observed')
    return dict(job=job,host=host,post_gate_complete=not reasons,missing=reasons,channels=channels,
                terminal_closed_ns=terminal['capture_stopped_boottime_ns'],cgroup_retired_before_close=terminal['cgroup_retired_before_close'],
                cgroup_coverage=coverage,gate_records=records,gate_file=gatefile.name,
                gate_sha256=hashlib.sha256(gatefile.read_bytes()).hexdigest(),archive=name,
                archive_sha256=packet['archive_sha256'][name],terminal=scope.evidence('capture-terminal.json'))


def audit(trial,work):
    packet=json.loads((trial/'packet.json').read_bytes())
    window=json.loads((trial/'window.json').read_bytes())
    raw=work/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    out=[]
    for row in window['jobs']:
        hosts=assigned(row['nodes'])
        evidence=[]
        for host in hosts:
            try: evidence.append(proof(raw,work/'temp/isc-f23-prolog',packet,row['job'],host))
            except (OSError,ValueError,TypeError,KeyError,tarfile.TarError) as err:
                evidence.append(dict(host=host,post_gate_complete=False,missing=[str(err)]))
        out.append(dict(job=row['job'],state=row['state'],hosts=evidence,post_gate_complete=
                        all(h['post_gate_complete'] for h in evidence) if hosts else None))
    return dict(trial=packet['trial'],jobs=out)


if __name__=='__main__':
    out,work,*trials=map(Path,sys.argv[1:])
    out.write_text(json.dumps([audit(t,work) for t in trials],indent=2,sort_keys=True)+'\n')
