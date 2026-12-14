"""Generate verifiable population and output indexes from archived results and their recorded releases."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess

here=Path(__file__).resolve().parent
base=here.parent
repo=here.parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def path(p):return str(p.relative_to(repo))
def canonical(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def code_sha(rev):
    if not rev:return None
    r=subprocess.run(['git','show',rev+':src/ambit/isc_campaign_v4_normalize.py'],capture_output=True)
    return hashlib.sha256(r.stdout).hexdigest() if not r.returncode else None

custody=load(here/'custody.json')
packets={}
# Published packets take precedence over duplicate dispatch-worktree copies.
dispatch=list((repo/'temp').glob('*/run/review/isc27_v4/stage_campaign/final_freeze/results/*/packet.json'))
dispatch+=list((repo/'temp').glob('*/review/isc27_v4/stage_campaign/final_freeze/results/*/packet.json'))
for p in [*sorted(dispatch),*sorted(base.glob('**/packet.json'))]:
    data=load(p)
    if data.get('capture_tag') and data.get('trial'):packets[data['capture_tag']]=(p,data)
def files(folder,patterns):
    return {path(p):sha(p) for pattern in patterns for p in sorted(folder.glob(pattern)) if p.is_file()}
tables=[]
outputs={}
def row(population,role,claim,outputs_for_row,producer=None,sources=None,**extra):
    if population in outputs:raise ValueError(population)
    outputs[population]=outputs_for_row
    tables.append(dict(population=population,role=role,claims=claim,output_set_sha256=canonical(outputs_for_row) if outputs_for_row else None,
                       producer=producer or 'unverified',sources=sources or [],**extra))

for tag,raw in custody.items():
    slot=raw['slot'] or tag
    p,data=packets.get(tag,(None,{}))
    expected=data.get('archive_sha256',{})
    if expected and expected!={n:x['sha256'] for n,x in raw['archives'].items()}:raise ValueError('Packet custody mismatch '+tag)
    scopes=[v for a in raw['archives'].values() for v in a['profiles']]
    sources=[f'custody.json#{tag}']
    rev=raw['launch_reader']
    role='historical test' if slot.startswith('h-v4-') else 'capture control'
    if p:
        sources.append(path(p))
        out=files(p.parent,['packet.json','reader.json*','summary.json','*.jsonl.gz','*.csv','metrics.json','science.json','ownership.json','job-timing.json','window.json','closure.json'])
    else:out={}
    producer=None
    if slot.endswith(('-81','-82')) and p:
        release=base/'multistep'/('round'+slot[-1])/'release.json'
        rev=load(release)['reader']['commit']
        sources.append(path(release));producer=dict(revision=rev,normalizer_sha256=code_sha(rev),basis='round release and report/export recipe')
    elif slot.endswith(('-32','-91')) and p:
        rev='c87ba958c5f4f56e55df5eda3a036c5e0bbb2b53'
        sources.append(path(base/'stage_campaign/round1_reader_replay/export.yml'))
        producer=dict(revision=rev,normalizer_sha256=code_sha(rev),basis='archived report names reader and export pins package')
    elif slot.endswith(('-61','-52')) and p:
        source=p.parent.parent/'reader-package.json'
        rev=load(source)['source_revision'];sources.append(path(source))
        producer=dict(revision=rev,normalizer_sha256=code_sha(rev),package=load(source)['archive_sha256'],basis='round-specific report-slot export package')
    elif slot.endswith('-51') and p:
        source=base/'delegation_suite/pilot-round-1/profile.json'
        rev=load(source)['reader'];sources.append(path(source))
        producer=dict(revision=rev,normalizer_sha256=code_sha(rev),basis='pilot profile; individual execution hash unverified')
    closure_driver=load(here/'historical-readers.json')['trials'].get(slot,{})
    closure_match=bool(p and (p.parent/'reader.json').is_file() and closure_driver.get('reader.json')==sha(p.parent/'reader.json'))
    provenance={'verified_output_match':closure_match}
    if closure_match:
        provenance.update(closure_driver)
        sources.append(path(here/'historical-readers.json'))
    if p and slot.endswith(('-11','-21','-90')):
        dispatch=p.parents[2]/'deployment/dispatch.sh'
        if dispatch.is_file() and 'AMBIT_FINAL_READER_ROOT' in dispatch.read_text() and rev:
            producer=dict(declared_revision=rev,normalizer_sha256=code_sha(rev),dispatch_sha256=sha(dispatch),
                basis='launch receipt and dispatch route; imported module hash at execution unverified')
    if p and slot.endswith(('-02','-03','-04')):
        roots={'02':'/var/lib/ambit-option-b/offline-round1-tree','03':'/nfshome/ambit-offline-round3-reader','04':'/nfshome/ambit-offline-q3-65240bdb'}
        if slot=='h-v4-noaa-04':roots['04']=roots['03']
        configured=roots[slot[-2:]]
        producer=dict(configured_directory=configured,
            surviving_sources=load(here/'historical-readers.json')['module_directories'].get(configured) or 'unverified',
            basis='closure routing and round report; imported module hash at execution unverified')
        sources.append(path(base/'stage_campaign/round2/close.sh'))
    projections=set(x['closed'] for x in scopes)
    claim='Capture qualification for '+tag
    if role=='historical test':
        if not scopes:claim='Failed setup and capture availability only'
        elif slot.endswith(('-81','-82')):claim='Historical route, declared intermediate lineage, question projections and science outcome'
        elif slot.endswith('-83'):claim='Interrupted multi-step test and capture availability only'
        else:claim='Historical natural-trial coverage, attributed operations and science outcome; inspect trial closure for limits'
    row('capture/'+tag,role,claim,out,producer,sources,
        trial=slot,closure_driver=provenance,launch_reader=raw['launch_reader'],profile_hashes=sorted({x['profile'] for x in scopes}),
        release_ids=sorted({x['release'] for x in scopes}),selected_channels=sorted({c for x in scopes for c in x['channels']}),
        nfs_handle=('absent' if scopes and all(not x['nfs_handle'] for x in scopes) else 'unverified'),
        archive_hashes={n:a['sha256'] for n,a in raw['archives'].items()},
        capture_closure='all materialized scopes closed' if projections=={True} else 'unverified',
        trial_closure=data.get('closure'),operator_receipts=raw['receipt_files'],packet_hashes_verified=bool(expected))
for p in sorted((here/'scenario-replays').glob('*.json')):
    r=load(p);scopes=r['profiles']
    row('scenario/'+p.stem,'scripted control','Historical delegation answers and SubmitTime sensitivity',files(p.parent,[p.name]),
        dict(replay_sha256=sha(here/'scenario_replay.py'),actual_modules=r['reader']),
        ['stage_h/scoped_inheritance/scenario_receipt.json',path(p)],release_ids=sorted({x['release'] for x in scopes}),
        profile_hashes=sorted({x['profile'] for x in scopes}),archive_hashes=sorted({x['archive'] for x in scopes}),
        capture_closure=all(x['closed'] for x in scopes),selected_channels=sorted({c for x in scopes for c in x['channels']}),
        nfs_handle=any(x['nfs_handle'] for x in scopes))
for p in sorted((here/'qualified-replays').glob('*.json')):
    r=load(p);row('job-key-replay/'+p.stem,'paired offline replay','Change in job ownership, operation and score hashes',
        files(p.parent,[p.name]),dict(revision=r['revision'],actual_modules=r['reader']),[path(p)],archive_hashes=sorted({x['transport'] for x in r['profiles']}),
        release_ids=sorted({x['release'] for x in r['profiles']}),profile_hashes=sorted({x['profile'] for x in r['profiles']}),
        selected_channels=sorted({c for x in r['profiles'] for c in x['channels']}),
        capture_closure=all(x['closed'] for x in r['profiles']),nfs_handle=any(x['nfs_handle'] for x in r['profiles']),
        profiles_ref=path(p)+'#profiles',input_manifest=r['manifest'],differences=not r['equal'])
for capsule in ('reconcile121401','reconcile121403'):
    for p in sorted((here/capsule).glob('*.json')):
        r=load(p);row('qualification/'+capsule+'/'+p.stem,'NFS control','File identity and open/close timing',
              files(p.parent,[p.name]),dict(driver='source control' if capsule.endswith('01') else 'packaged runtime',
                   driver_sha256=sha(here/'drivers'/(capsule+'.py')),runtime_sha256=sha(here/'runtime.pyz') if capsule.endswith('03') else None),
              [path(p)],release_ids=[r['release']],profile_hashes=[r['profile']],archive=r['archive'],
              archive_hashes={'sealed_capture_manifest':r['capture'],'reconstructed_manifest':r['replay']},capture_manifest=r['capture'],reconstructed_manifest=r['replay'],selected_channels=r['channels'],
              nfs_handle=bool(r['identity']),sidecar=r['sidecar'],domain=r['domain'],capture_closure='reconstructed and verified',slurm_outcome=r['accounting'])
for p in sorted((base/'multistep/round3/replay').glob('h-v4-*')):
    prior=next((r for r in tables if r.get('trial')==p.name),{})
    pin=load(base/'multistep/round3/reader.json')
    row('multistep-corrected/'+p.name,'historical test replay','Corrected route, questions, components and setup flags',
        files(p,['*.json*']),dict(revision=pin['commit'],normalizer_sha256=pin['files']['src/ambit/isc_campaign_v4_normalize.py'],
        metrics_sha256=sha(base/'multistep/round3/report_metrics.py')),['multistep/round3/export.yml',prior.get('population')])
# Preserve disaggregated science and fairness outputs even where the old exporter
# did not record its executing source. A checkout hash alone cannot fill that gap.
for folder,pattern,claim in [('stage_f21/validation/s1_path_rule','s1-*.json','V4 Q1 declared substitute-path sensitivity'),
    ('stage_f21/validation/facts','*.json','Generic question templates and independent fixture facts')]:
    directory=base/folder
    for p in sorted(directory.glob(pattern)):
        archive_hashes=load(p).get('archive_sha256',{})
        parent=[r for r in tables if r['population']=='scenario/'+p.stem and r.get('archive_hashes')]
        source_fields={}
        if parent and archive_hashes and set(archive_hashes.values())==set(parent[0]['archive_hashes']):
            source_fields={k:parent[0][k] for k in ('capture_closure','profile_hashes','release_ids','selected_channels','nfs_handle')}
        row(folder+'/'+p.stem,'historical analysis',claim,files(directory,[p.name]),
            sources=[path(directory.parent/'README.md')],archive_hashes=archive_hashes or 'unverified',**source_fields)
# Secondary adjudications have independently versioned producers.
for folder,meta in [
    ('delegation_suite/fairness-freeze','reader-lock.json'),('delegation_suite/campaign-start','replay.yml'),
    ('delegation_suite/pilot-round-1/review','ownership.yml'),('delegation_suite/pilot-round-1/script-guard','replay.yml'),
    ('stage_h/scoped_inheritance','scenario_receipt.json'),('stage_h/identifier_only_inheritance','receipt.json'),
    ('stage_f','release.json'),('stage_f2','release.json'),('stage_f21/validation','generic.md'),
    ('stage_f21/validation/s1_path_rule','README.md'),('stage_f21/validation/s3c_frozen_replay','results.json'),
    ('stage_h/s3_slurm_links','score_slot.py'),('stage_campaign/scorer_v2','freeze.json'),
    ('stage_campaign/scorer_v3','freeze.json'),('stage_campaign/scorer_v4','freeze.json'),
    ('stage_campaign/scorer_v5','README.md'),('stage_campaign/scorer_v5_review','README.md'),
    ('stage_campaign/partial_answers','reader-delta.sha256'),('stage_campaign/offline_witness_reader','MEMBERS.sha256'),
    ('stage_campaign/writable_guard','rescore.yml'),('stage_campaign/stable_launcher','REPORT.md'),
    ('stage_campaign/strict_admission','README.md'),('stage_campaign/round1/tree_reader','README.md'),
    ('stage_campaign/round4/process_model','source-pins.json'),('stage_campaign/round4/reader-review','README.md'),('stage_campaign/round2/analysis','README.md'),('stage_campaign/round3/analysis','README.md'),('stage_campaign/round1/lammps_review','README.md'),('stage_f21','release.json'),('stage_f23/qualification','release.json'),
    ('stage_f24/qualification','README.md'),('stage_e/e2b_overhead','README.md'),('stage_f21/e4_darshan','receipt.json'),('stage_e/e2_overhead','README.md'),('stage_e/d1_interference','README.md'),('stage_e/d3_noaa','README.md'),('stage_campaign/rehearsal','README.md'),
    ('stage_campaign/scorer_v5_review/f24','qualifications.json'),('stage_campaign/qualification','freeze.json'),
    ('stage_campaign/final_freeze/ownership','README.md'),('stage_campaign/final_freeze/library_guard','README.md'),
    ('nfs_fh','receipt.json'),('nfs_fh/integration','README.md')]:
    directory=base/folder
    if not directory.is_dir():continue
    pubs=files(directory,['*.json','*.json.gz','*.csv','*.jsonl.gz','*/answers.jsonl.gz','*/components.jsonl.gz','units/*.summary.json','*scores*.md','summary.md','REPORT.md','prospective_results.md'])
    producer=None; evidence=directory/meta
    if folder.endswith('scoped_inheritance'):producer=load(evidence)['code_sha256']
    elif folder.endswith('fairness-freeze'):producer=load(evidence)
    elif folder.endswith('s3c_frozen_replay'):
        a=load(evidence);producer=dict(commit=a['frozen_commit'],scorer_manifest=a['scorer_manifest'])
    elif folder.endswith('offline_witness_reader'):producer=dict(bundle_sha256=sha(directory/'reader.tar.gz'),members_sha256=sha(evidence))
    elif meta=='freeze.json' and evidence.is_file():
        f=load(evidence)
        if 'sources' in f:producer=dict(declared_source_hashes=f['sources'],basis='freeze declaration; execution unverified')
    elif folder.endswith('script-guard'):producer=dict(revision='9f2abe3fa246f31142c9666ef0e82a31a1eb20dd',invocation=sha(evidence))
    elif folder.endswith('campaign-start'):producer=dict(base='0f2d61013f6f2f264545a19028e9d2aa235f2f37',overlay_invocation=sha(evidence),effective_overlay_hashes='unverified')
    if folder.endswith('process_model'):producer=load(evidence)
    if folder.endswith('/tree_reader'):producer=load(directory/'verification.json')['reader_sources']
    if folder.endswith('campaign-start'):
        tracked=subprocess.check_output(['git','log','-1','--diff-filter=A','--format=%H','--',path(directory/'per-round.csv')],text=True).strip()
        names=('isc_campaign_q3_submissions','isc_campaign_witnesses','isc_campaign_public_inputs','isc_campaign_v4_normalize')
        if tracked:
            producer['publication_commit']=tracked
            producer['reconstructed_publication_source_hashes']={n:hashlib.sha256(subprocess.check_output(['git','show',tracked+':src/ambit/'+n+'.py'])).hexdigest() for n in names}
    analysis_claim={
        'delegation_suite/campaign-start':'Pilot Q1 path fairness, Q7 and lifetime coverage',
        'stage_h/scoped_inheritance':'Scoped ownership and operations by job and step',
        'stage_h/identifier_only_inheritance':'Effect of removing time-only external-launcher exclusion',
        'stage_campaign/round4/process_model':'Thread-group exec handover and process attribution',
        'stage_f21/e4_darshan':'Darshan baseline coverage by workflow',
        'stage_f21/validation/s3c_frozen_replay':'S3c whole-answer comparison against independent witnesses',
        'stage_campaign/round4/reader-review':'Q3 submitted set and background execution comparison',
        'stage_campaign/round1/tree_reader':'Job-tree attribution of traced file reads and operations',
        'nfs_fh/integration':'Earlier standalone cross-worker identity, atomic replacement and LAMMPS restart controls',
    }.get(folder,'Historical '+folder+' results only')
    row(folder,'historical analysis',analysis_claim,pubs,producer,[path(evidence)] if evidence.is_file() else [])
for slot,proof in load(here/'report-export-verification.json').items():
    parent=next(r for r in tables if r.get('trial')==slot)
    row('report-export/'+slot,'offline report verification','Graph serialization and verified report-output digests',
        proof['outputs'],dict(actual_modules=proof['reader'],driver_sha256=proof['report_driver_sha256']),
        [parent['population'],path(here/'report-export-verification.json')],input_manifest=proof['input_manifest'],
        **{k:parent.get(k) for k in ('capture_closure','profile_hashes','release_ids','archive_hashes','selected_channels','nfs_handle','trial_closure','operator_receipts')})
for r in tables:
    if r['population'].startswith('multistep-corrected/'):
        parent=next((x for x in tables if x.get('trial')==r['population'].split('/')[-1] and x.get('archive_hashes')),None)
        if parent:
            for k in ('capture_closure','profile_hashes','release_ids','archive_hashes','selected_channels','nfs_handle','trial_closure','operator_receipts'):
                r.setdefault(k,parent.get(k))
    for key in ('capture_closure','profile_hashes','release_ids','archive_hashes','selected_channels','nfs_handle','trial_closure','operator_receipts'):
        if r.get(key) is None:r[key]='unverified'
    if not outputs[r['population']]:r['output_status']='unverified'
(here/'ledger.json').write_text(json.dumps(tables,indent=2,sort_keys=True)+'\n')
(here/'output-hashes.json').write_text(json.dumps(outputs,indent=2,sort_keys=True)+'\n')

with (here/'ledger.csv').open('w',newline='') as stream:
    writer=csv.writer(stream)
    writer.writerow(['population','role','consuming claim or analysis','reader provenance','output set SHA256','NFS handle extension','capture closure'])
    for r in tables:
        writer.writerow([r['population'],r['role'],r['claims'],json.dumps(r['producer'],sort_keys=True),r['output_set_sha256'],r['nfs_handle'],r['capture_closure']])
