"""Audit the natural trial from its exported transport, receipts and independent records."""
from pathlib import Path
import collections, gzip, hashlib, json, os, re, tarfile, tempfile
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import analyze
from src.ambit.isc_campaign_shell_index import read_groups

OUT=Path(__file__).parent
ROOT=(OUT/"evidence/a1noaa").resolve()
if not ROOT.exists():
    ROOT=Path("temp/isc-campaign-shell-f23rha1noaa").resolve()
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def write(name,obj):(OUT/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def pack(name,obj):(OUT/name).write_bytes(gzip.compress(json.dumps(obj,separators=(',',':')).encode(),mtime=0))
login=ROOT/'white-lion-login-evidence.tar.gz'
digest=sha(login.read_bytes())
with tempfile.TemporaryDirectory() as tmp, tarfile.open(login) as t:
    path=Path(tmp)
    os.link(login,path/login.name)
    def archived(member):return json.load(t.extractfile(member))
    members={m.name:m for m in t.getmembers()}
    journal="harness/evidence/journal/"
    term=archived('replay/capture-terminal.json')
    storage=archived('replay/capture-storage-report.json')
    sums = t.extractfile('replay/SHA256SUMS').read().decode().splitlines()
    for line in sums:
        sig,member=line.split("  ",1)
        assert sha(t.extractfile("replay/"+member).read())==sig,member
    outcome=archived(journal+'hermes-outcome.json')
    groups=archived('harness/evidence/shell-receipts.json')
    def staged(name,data):
        dest=path/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(data))
        return {"sha256":sha(dest.read_bytes())}
    files={k:staged(k,v) for k,v in {'shell-receipts.json':groups,'journal/hermes-outcome.json':outcome,'trial.json':dict(id="isc-campaign-shell-f23rha1noaa",workflow='noaa',cohort='ordinary')}.items()}
    calls,issues=read_groups(path/'shell-receipts.json')
    manifest=dict(files=files,calls=calls,jobs={},archives=[dict(path=login.name,sha256=digest,host='white-lion-login',job=None)],unmatched=[])
    data=normalize(path,manifest,historical=True)
    assert any('capture did not close' in x for x in data['source_failures'])
    report=analyze(data,load(Path('review/isc27_v4/stage_h/agent_campaign_v4_refined_discrepancies.json')),complete=False)
    scores=report['questions']
    pack('noaa-units.json.gz',scores['rows'])
    workers={}
    for i in range(1,5):
        h=f'white-lion-node{i}'
        worker=ROOT/(h+'-evidence.tar.gz')
        with tarfile.open(worker) as a:
            w=json.load(a.extractfile('qualification.json'))
            workers[h]=dict(archive=sha(worker.read_bytes()),members=a.getnames(),observed=w['observed'],flagged=w['flagged'],restored=w['restored_idle_hook'])
            assert not w['observed'] and not w['flagged']
    proposals=[c['id'] for m in outcome['messages'] for c in m.get('tool_calls') or []]
    responses=[m.get('tool_call_id') for m in outcome['messages'] if m.get('role')=='tool']
    gids=[g['tool_call_id'] for g in groups if g.get('tool_call_id')]
    receipt_check=dict(proposals=len(proposals),responses=len(responses),groups=len(groups),unique=len(set(gids)),missing=sorted(set(proposals)-set(gids)),extra=sorted(set(gids)-set(proposals)),one_to_one=collections.Counter(proposals)==collections.Counter(responses)==collections.Counter(gids),issues=issues,statuses=collections.Counter(c['status'] for c in calls.values()))
    wires=[n for n in members if n.startswith(journal+'wire-') and n.endswith('/response.json')]
    baddies=[];status=collections.Counter()
    for n in wires:
        x=archived(n);status[x['status']]+=1
        if sha(t.extractfile(n[:-5]).read())!=x['sha256']:baddies.append(n)
    provider=[n for n in members if n.startswith(journal+'provider-') and n.endswith('/request.json')]
    pend=[n for n in provider if n.replace('request.json','response.json') not in members and n.replace('request.json','error.json') not in members]
    storage_samples=[json.loads(l) for l in (ROOT/'reserve-watchdog.jsonl').read_text().splitlines()]
    proxies={}
    for folder in (ROOT/'proxy').iterdir():
        end=load(folder/'end.json');log=folder/'access.log'
        proxies[folder.name]=dict(policy_stable=end.get('policy_stable'),issues=end['issues'],bytes=log.stat().st_size if log.exists() else None,hash_matches=sha(log.read_bytes())==end.get('access_log',{}).get('sha256') if log.exists() else None)
    execs=[o for o in data['operations'] if o['operation']=='exec']
    attempts=[o for o in execs if Path(o['filename']).name in {'sbatch','srun','salloc','sattach'}]
    times=[x['boot_ns'] for g in groups for x in g['records'] if x.get('event')=='dispatch']
    start=json.loads(t.extractfile('replay/process/events.jsonl').readline())['payload']['started_boot_ns']
    setup_times=dict(first_receipt_after_process_sensor_start_s=(min(times)-start)/1e9,first_to_last_initial_receipt_s=(max(times)-min(times))/1e9)
    executor_delays = {}
    for group in groups:
        call = group.get("tool_call_id")
        if not call:
            continue
        dispatch = [r["boot_ns"] for r in group["records"] if r.get("event") == "dispatch"]
        executor = [r["boot_ns"] for r in group["records"] if r.get("event") == "executor"]
        executor_delays[call] = (min(executor)-min(dispatch))/1e9 if executor and dispatch else None
    setup_times["initial_dispatch_to_first_executor_record_s"] = executor_delays
    ensure=[(g['tool_call_id'],[(x.get('status'),str(x.get('result'))[:500]) for x in g['records'] if x.get('event')=='hermes-return']) for g in groups if any('ensurepip.bootstrap()' in (x.get('args') or {}).get('command','') for x in g['records'])]
    summary=dict(archive=login.name,sha256=digest,terminal={k:term[k] for k in ('capture_lifecycle_complete','measurement_complete','collector_exit_codes','errors','collector_failures','observed_output_bytes','stop_reason','raw_sources_finalized')},storage_terminal={k:storage[k] for k in ('archive_publication_complete_for_closed_streams','errors','measurement_complete')},source_failures=data['source_failures'],verified_manifest_members=len(sums),stream_receipts=list(storage['archive_terminal_receipts']),worker_archives=workers,
      receipt_check=receipt_check,transcript=dict(completed=outcome['completed'],failed=outcome['failed'],partial=outcome['partial'],messages=collections.Counter(m.get('role') for m in outcome['messages']),api_calls=outcome['api_calls'],provider_attempts=len(provider),missing_provider_terminals=pend,verified_wire_responses=len(wires)-len(baddies),bad_wires=baddies,http=status,wire_dirs=sum(m.isdir() and n.startswith(journal+'wire-') and n.count('/')==3 for n,m in members.items()),provider_errors=sum(n.endswith('/error.json') and n.startswith(journal+'provider-') for n in members)),
      ensurepip=ensure,scoped_launcher_execs=[o['id'] for o in attempts],operations=collections.Counter(o['operation'] for o in data['operations']),proxy=proxies,unit_counts=collections.Counter(u['question'] for u in data['question_units']),rates=scores['rates'],scope_deficits=scores['scope_deficits'],indicator=report['pattern_that_defeats_existing_scopes']['indicator'],delays=setup_times,watchdog=storage_samples,local_export_bytes={p.name:p.stat().st_size for p in ROOT.glob('*-evidence.tar.gz')})
    write('noaa-summary.json',summary)
