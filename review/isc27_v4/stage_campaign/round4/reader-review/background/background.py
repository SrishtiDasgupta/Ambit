"""Offline login process-lifetime and exec audit of all nine scheduled calls populations."""
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path
import base64
import csv
import gzip
import hashlib
import json
import tarfile

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parents[2]
ROOT = next(p for p in HERE.parents if (p/'src/ambit').is_dir())
PROCESS = 'replay/process/events.jsonl'
SUCCESS = 'replay/success/events.jsonl'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw)


def audit(round_no, workflow):
    slot = f'h-v4-{workflow}-0{round_no}'
    directory = CAMPAIGN/f'round{round_no}'
    base = directory/'storage'/slot if round_no==1 else directory/slot
    packet = read(base/'packet.json')
    # Reviewed projection uses the same Q3 answers as the original release.
    reviewed = CAMPAIGN/'round3/rescore'/(slot+'.json.gz')
    reader = reviewed if round_no<3 else base/'reader.json'
    rows = [r for r in read(reader)['questions']['rows'] if r['question']=='Q3']
    raw = ROOT/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    jp = raw/'operator-events.jsonl'
    journal = [json.loads(l) for l in jp.read_bytes().splitlines()]
    header = journal[0]
    assert header['trial']==slot and header['record']=='enroll' and journal[-1]['record']=='closed'
    envelopes = [r for r in journal if r['record']=='event']
    assert all((r['sender_pid'],r['sender_uid'])==(header['pid'],header['uid']) for r in envelopes)
    events = [r['event'] for r in envelopes]
    assert [r['seq'] for r in events]==list(range(1,len(events)+1))
    ends = {r['call']:r for r in events if r['kind']=='hermes-return'}
    starts = {r['call']:r for r in events if r['kind']=='dispatch'}
    assert starts.keys()==ends.keys()=={r['unit'][0] for r in rows}
    bindings = [r for r in events if r['kind']=='executor' and r['role']!='session_init']
    path = raw/'white-lion-login-evidence.tar.gz'
    assert digest(path.read_bytes())==packet['archive_sha256'][path.name]
    with tarfile.open(path) as a:
        def member(name): return a.extractfile(name).read()
        pins = {k:v for v,k in (l.split('  ',1) for l in member('replay/SHA256SUMS').decode().splitlines())}
        def verified(name):
            data=member(name)
            assert digest(data)==pins[name.removeprefix('replay/')]
            return data
        binding=json.loads(verified('replay/capture-binding.json'))
        assert (binding['source_host'],binding['boot_id'])==(header['host'],header['boot'])
        pr=[json.loads(l) for l in verified(PROCESS).splitlines()]
        sx=[json.loads(l) for l in verified(SUCCESS).splitlines()]
    stream=sorted((r['payload'] for r in pr if r['record_kind']=='event'),
                  key=lambda r:(r['common']['boot_ns'],r['common']['sequence']))
    terminal=next(r['payload'] for r in reversed(pr) if r['record_kind']=='health')
    assert terminal['status']=='stopped' and not any(terminal[k] for k in (
        'ring_reservation_failures','abi_records_rejected','userspace_write_failures'))
    forks=defaultdict(list)
    for r in stream:
        if r['event_kind']=='fork':
            forks[r['event']['child_pid']].append(r['common'])
    seeds={}
    for b in bindings:
        ms=[c for c in forks[b['pid']] if b['begin']<=c['boot_ns']<=b['boot_ns']]
        if len(ms)!=1: raise ValueError((slot,b['seq'],'ambiguous executor birth'))
        key=ms[0]['sequence']
        assert key not in seeds
        seeds[key]=b
    live={}; history=defaultdict(list); lifetimes=[]; execs=defaultdict(list)
    for record in stream:
        c,e,k=record['common'],record['event'],record['event_kind']
        at,seq=c['boot_ns'],c['sequence']
        pid=c['pid']
        actor=live.get(pid)
        if actor is not None:
            actor['observed_tgids'].add(c['tgid'])
            actor['last_at'],actor['last_sequence']=at,seq
        if k=='fork':
            child=e['child_pid']
            if child in live:
                raise ValueError((slot,seq,'unclosed attributed PID reused'))
            parent=live.get(e['parent_pid'])
            seed=seeds.get(seq)
            if not seed and not parent: continue
            if seed and parent and seed['call']!=parent['call']: raise ValueError('conflicting call roots')
            item=dict(call=seed['call'] if seed else parent['call'],pid=child,birth_ns=at,start_sequence=seq,
                      start_kind='fork',parent_start=parent['start_sequence'] if parent else None,root=seed['seq'] if seed else parent['root'],
                      observed_tgids=set(),last_at=at,last_sequence=seq,exit_ns=None,exit_sequence=None)
            if seed: item['observed_tgids'].add(child)
            live[child]=item;lifetimes.append(item);history[child].append(item)
        elif k=='exec':
            if e['old_pid']!=e['pid'] and (e['old_pid'] in live or e['pid'] in live):
                old=live.pop(e['old_pid'],None)
                leader=history[e['pid']][-1] if history[e['pid']] else None
                if (not old or not leader or leader['call']!=old['call'] or leader['exit_ns'] is None
                        or leader['exit_ns']>=at or e['pid'] in live or c['tgid']!=e['pid']):
                    raise ValueError((slot,seq,'unreconciled kernel exec handover'))
                old.update(exit_ns=at,exit_sequence=seq)
                actor=dict(call=old['call'],pid=e['pid'],birth_ns=at,start_sequence=seq,start_kind='exec-handover',
                           parent_start=old['start_sequence'],former_leader=leader['start_sequence'],root=old['root'],
                           observed_tgids={e['pid']},last_at=at,last_sequence=seq,exit_ns=None,exit_sequence=None)
                live[e['pid']]=actor;lifetimes.append(actor);history[e['pid']].append(actor)
            if actor:
                execs[actor['call']].append(dict(sequence=seq,pid=e['pid'],at=at,
                        start_sequence=actor['start_sequence'],image=base64.b64decode(e['filename']['data']).decode()))
        elif k=='exit':
            ended=live.pop(e['pid'],None)
            if ended: ended.update(exit_ns=at,exit_sequence=seq)
    native={}; reference_success=defaultdict(list)
    for envelope in sx:
        r=envelope['payload']
        if 'filename' not in r or 'exec_pid' not in r: continue
        pid,at,seq=r['tgid'],r['boot_ns'],r['sequence']
        rec=dict(sequence=seq,pid=pid,at=at,image=base64.b64decode(r['filename']['data']).decode())
        native[seq]=rec
        lives=history[pid]
        i=bisect_right(lives,at,key=lambda row:row['birth_ns'])-1
        if i>=0:
            life=lives[i]
            if life['exit_ns'] is None or at<=life['exit_ns']:
                reference_success[life['call']].append(rec)
    out={}
    for call,start in starts.items():
        end=ends[call];t=end['boot_ns'];cs=[x for x in lifetimes if x['call']==call]
        survivors=[];uncertain=[]
        for x in cs:
            if x['birth_ns']>t or x['exit_ns'] is not None and x['exit_ns']<=t:continue
            if x['observed_tgids'] and x['pid'] not in x['observed_tgids']:continue
            known=x['pid'] in x['observed_tgids'] and x['last_at']>t
            (survivors if known else uncertain).append(x['start_sequence'])
        def comparison(view):
            r,=[r for r in rows if r['unit']==[call] and r['view']==view]
            ords=[ref['ordinal'] for ref in r['evidence'] if ref.get('member')==SUCCESS]
            if r['label']=='resolved':
                assert [native[n]['image'] for n in ords]==r['value']['login_execs']
            else: assert not ords
            return dict(label=r['label'],total=len(ords),after=sum(native[n]['at']>t for n in ords),sequences=ords)
        independent=execs[call];v3=reference_success[call]
        vals=dict(return_ns=t,dispatch_seq=start['seq'],return_seq=end['seq'],sessions=end['sessions'],
                  bindings=[dict(seq=b['seq'],role=b['role'],pid=b['pid'],session=b['session']) for b in bindings if b['call']==call],
                  survivors=survivors,unconfirmed=uncertain,independent=dict(total=len(independent),after=sum(x['at']>t for x in independent),
                  records=independent),V3_overlay=dict(total=len(v3),after=sum(x['at']>t for x in v3),sequences=[x['sequence'] for x in v3]),
                  AMBIT=comparison('AMBIT'),V4=comparison('V4'))
        vals['V3_call_label']=next(r['label'] for r in rows if r['unit']==[call] and r['view']=='V3')
        out[call]=vals
    for x in lifetimes:x['observed_tgids']=sorted(x['observed_tgids'])
    return dict(slot=slot,tag=packet['capture_tag'],source=dict(archive_sha256=packet['archive_sha256'][path.name],
        process_sha256=pins['process/events.jsonl'],success_sha256=pins['success/events.jsonl'],journal_sha256=digest(jp.read_bytes()),
        reader=str(reader.relative_to(ROOT)),reader_sha256=digest(reader.read_bytes()),host=header['host'],boot=header['boot'],
        process_terminal=terminal),raw_V3_execs=len(native),calls=out,lifetimes=lifetimes,
        success_records=[native[i] for i in sorted(set(n for c in out.values() for v in ('AMBIT','V4','V3_overlay') for n in c[v]['sequences']))])


def render():
    trials=[]; detail=[]; survivor_rows=[]; call_rows=[]
    for rnd in range(1,4):
        for workflow in ('noaa','lammps','gr4j'):
            data=audit(rnd,workflow)
            slot=data['slot']
            calls=data['calls']
            native={r['sequence']:r for r in data['success_records']}
            lifetimes={r['start_sequence']:r for r in data['lifetimes']}
            for call,c in calls.items():
                t=c['return_ns']
                # Reconcile the independent event stream against the V3 host records,
                # allowing different ordering between concurrent processes.
                for post in (False,True):
                    expected=Counter((r['pid'],r['image']) for r in c['independent']['records'] if not post or r['at']>t)
                    actual=Counter((native[s]['pid'],native[s]['image']) for s in c['V3_overlay']['sequences']
                                   if not post or native[s]['at']>t)
                    assert actual==expected,(slot,call,post)
                ancestors={}
                for record in c['independent']['records']:
                    key=record['start_sequence']
                    chain=[]
                    while key is not None:
                        chain.append(key)
                        key=lifetimes[key]['parent_start']
                    ancestors[record['sequence']]=chain
                for seq in c['survivors']:
                    life=lifetimes[seq]
                    own=[r for r in c['independent']['records'] if r['start_sequence']==seq]
                    branch=[r for r in c['independent']['records'] if seq in ancestors[r['sequence']]]
                    post=sum(r['at']>t for r in own)
                    survivor_rows.append([slot,call,life['pid'],seq,life['birth_ns'],t,c['return_seq'],
                        life['last_at'],life['last_sequence'],life['exit_ns'],life['exit_sequence'],
                        len(own),post,len(branch),sum(r['at']>t for r in branch)])
                nums=[c[k][n] for k in ('independent','AMBIT','V3_overlay','V4') for n in ('total','after')]
                call_rows.append([slot,call,c['return_seq'],len(c['survivors']),len(c['unconfirmed']),
                                  c['V3_call_label'],c['AMBIT']['label'],c['V4']['label'],*nums])
                if c['survivors'] or c['sessions']:
                    detail.append([slot,call,len(c['survivors']),*nums])
            for cohort,cc in [('all',list(calls.values())),('surviving calls',[c for c in calls.values() if c['survivors']])]:
                selected=[r for r in survivor_rows if r[0]==slot]
                trials.append([slot,cohort,len(cc),len(selected),sum(r[12]==0 for r in selected),
                               sum(len(c['unconfirmed']) for c in cc),data['raw_V3_execs'],
                               *[sum(c[k][n] for c in cc) for k in ('independent','AMBIT','V3_overlay','V4') for n in ('total','after')]])
            (HERE/(slot+'.json.gz')).write_bytes(gzip.compress(json.dumps(data,sort_keys=True).encode(),mtime=0))
    def write(name,header,rows):
        with (HERE/name).open('w') as stream:
            out=csv.writer(stream);out.writerow(header);out.writerows(rows)
    counts=[k+'_'+n for k in ('independent','AMBIT','V3_reference_overlay','V4') for n in ('total','after_return')]
    write('trials.csv',['trial','population','calls','confirmed_surviving_processes','survivors_zero_later_own_exec',
                        'unconfirmed','V3_all_login_successful_execs',*counts],trials)
    write('calls.csv',['trial','call','return_journal_seq','survivors','unconfirmed','V3_call_label','AMBIT_label','V4_label',*counts],call_rows)
    write('survivors.csv',['trial','call','pid','start_process_seq','birth_ns','return_ns','return_journal_seq','last_seen_ns',
                           'last_seen_process_seq','exit_ns','exit_process_seq','own_total_exec','own_after_return_exec',
                           'subtree_total_exec','subtree_after_return_exec'],survivor_rows)
    lines=['# Background login processes in Rounds 1–3','',
           'Counts are login exec events, including repeated invocations. Each pair is total / after the originating call returned. A survivor is a distinct, witnessed process lifetime already alive when the call returned and observed again afterward. The audit scans every dispatched call, including foreground calls. Slurm worker processes are outside this population.',
           '', '| Trial | Calls | Surviving calls / processes | Independent process stream | AMBIT credited | V3 raw, whole login | V3 with reference call labels | V4 credited |',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for row in trials[::2]:
        slot,_,num,procs,_,_,raw,*values=row
        def pair(i):return f'{values[i]} / {values[i+1]}'
        lines.append(f'| {slot} | {num} | {sum(r[0]==slot for r in detail)} / {procs} | {pair(0)} | {pair(2)} | {raw} | {pair(4)} | {pair(6)} |')
    lines+=['','V3 records the login execs but its standalone Q3 answer is unknown for every call. The reference overlay locates V3 records using the independently reconstructed lifetime and return boundary. The whole-login column includes unassigned work and session initialization. A V4 after-return count of zero is a consequence of its dispatch-to-return join. Counts of credited records can be zero when the answer label is unknown. The call ledger preserves that distinction.',
            '', '## Calls with surviving processes','','| Trial | Call suffix | Survivors | Independent | AMBIT | V3 reference overlay | V4 |','|---|---|---:|---:|---:|---:|---:|']
    for slot,call,n,*vs in detail:
        lines.append('| '+' | '.join([slot,call.removeprefix('chatcmpl-tool-'),str(n),*[f'{a} / {b}' for a,b in zip(vs[::2],vs[1::2])]])+' |')
    lines+=['',f'Across these {len(detail)} calls, {len(survivor_rows)} processes survived return. {sum(r[12]==0 for r in survivor_rows)} had zero later execs in their own lifetime; {sum(r[14]==0 for r in survivor_rows)} also had zero later execs in their descendant subtree. A later exit is a survival witness even when no further program executes. Each surviving process has a witnessed exit in this dataset. None required an inferred end of lifetime. The six returned sessions lack final-status events in their operator journals; process exits establish survival and termination timing, independently of a harness session exit code.',
            '', '**Independent check.** The root of each walk is the unique fork of the supervised executor PID inside its recorded spawn interval on the same host and boot. The audit follows kernel fork, exec and exit events by PID and witnessed birth, clears exited lifetimes, and handles a leader handover using the kernel’s old-PID/new-PID exec and earlier leader exit. It counts processes with a witnessed thread-group leader identity; a thread alone cannot establish a second process. It excludes session initialization and requires a strictly later event for survival. All nine login process streams closed with zero recorded reservation, rejection and write losses. The process source is separate from the successful-exec stream; the reference and AMBIT share the authenticated executor binding.',
            '', '**One disagreement.** In Round 1 LAMMPS, call `chatcmpl-tool-9d20d0c1352260e9` had 12 independent execs and 12 V3-visible execs. Frozen AMBIT and V4 credited seven. The five missing successful-exec observations are sequences 53–57 surrounding the Apptainer handover (process sequence 395). All preceded return. The background calls show exact agreement between the independent and AMBIT counts. V3’s reference overlay matches independent per-call PID/image multiplicities for all nine slots before and after return.',
            '', '[Trial and surviving-call populations](trials.csv) · [Every call](calls.csv) · [Per-process lifetimes, own and subtree counts](survivors.csv) · [Offline replay](background.py)',
            '', 'Each per-trial compressed JSON includes archive and source hashes, host/boot, call journal sequences, native PID/image/sequence/time, parent-lifetime references, and the original scored labels and successful-exec ordinals. Replay uses the original three Round 3 readers and the reviewed Round 1–2 projections. Reproduce from the checkout with Python 3.11 or later by running this directory’s background.py.']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    render()
