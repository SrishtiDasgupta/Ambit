import base64,csv,gzip,hashlib,json,shutil,sys,tarfile
from collections import Counter,defaultdict
from pathlib import Path
from src.ambit.isc_campaign_public_inputs import declarations
from src.ambit.isc_campaign_public_operations import _category
root=Path.cwd()
dest=root/'review/isc27_v4/stage_campaign/round1_reader_replay'
def compact(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def write(p,o):p.write_text(json.dumps(o,indent=2,sort_keys=True)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def zipped(p,b):p.write_bytes(gzip.compress(b,mtime=0))
def read(p):return json.loads(p.read_bytes())
def table(name,cols,rows):
 with (dest/name).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(cols);w.writerows(rows)
views=['V1','V2','V3','V4','AMBIT']
summary=[]; counts=[]; answers=[]; q5=[]; q5wide=[]; differences=[]
for slot,checkout in [('h-v4-noaa-32','reader-round-one'),('h-v4-lammps-32','reader-round-one'),('h-v4-gr4j-32','provider-deploy'),('h-v4-lammps-91','provider-deploy')]:
 out=dest/slot;out.mkdir(exist_ok=True)
 base=root/'temp'/checkout/'run/review/isc27_v4/stage_campaign/final_freeze/results'/slot
 packet=read(base/'packet.json'); flow=packet['workflow']; raw=root/'temp'/checkout/'run/temp'/('isc-campaign-shell-'+packet['capture_tag'])
 assert not packet['stop_events'] and all(v['complete'] for v in packet['closure'].values())
 assert {p.name:sha(p) for p in raw.glob('*-evidence.tar.gz')}==packet['archive_sha256']
 for name in ('packet.json','science.json','window.json','closure.json','fixture.json','before-agent.json','after-activation.json'):
  shutil.copyfile(base/name,out/name)
 for name in ('journal-loop-policy.json','operator-events.jsonl'):
  shutil.copyfile(raw/name,out/name)
 receipts=[{'call':r.get('tool_call_id'),'api_request_id':r.get('api_request_id'),'status':r.get('status'),'records':[{k:v for k,v in e.items() if k!='argv'} for e in r.get('records', [])]} for r in read(raw/'shell-receipts.json')]
 write(out/'tool-calls.json',receipts)
 logs=out/'proxy'
 logs.mkdir(exist_ok=True)
 for access in sorted((raw/'proxy').glob('*/access.log')):
  shutil.copyfile(access,logs/(access.parent.name+'.txt'))
 # Give baseline analysts the native argv and truncation fields for the observed UID.
 with gzip.GzipFile(str(out/'exec-records.jsonl.gz'),'wb',mtime=0) as stream:
  for path in sorted(raw.glob('*-evidence.tar.gz')):
   host=path.name.removesuffix('-evidence.tar.gz')
   with tarfile.open(path) as trace:
    for m in trace:
     if not m.name.endswith('replay/success/events.jsonl'):continue
     for line in trace.extractfile(m):
      rec=json.loads(line)
      payload=rec['payload']
      if payload.get('uid')==39200065 and rec['record_kind']=='observation':
       stream.write(compact(dict(host=host,member=m.name,payload=payload)).encode()+b'\n')
 src=base/'reader.json'
 zipped(out/'reader.json.gz',src.read_bytes()); assert gzip.decompress((out/'reader.json.gz').read_bytes())==src.read_bytes()
 orig=read(src)
 replay=json.loads(gzip.decompress(base64.b64decode((root/'temp/round1-handoff'/(slot+'.b64')).read_bytes())))
 assert replay['slot']==slot
 ops=replay.pop('operations');zipped(out/'operations.jsonl.gz',b''.join(compact(o).encode()+b'\n' for o in ops))
 for n,body in replay.pop('scheduler_files').items():
  p=out/n;p.parent.mkdir(exist_ok=True);p.write_text(body)
 scores=replay.pop('questions')
 zipped(out/'witness-rows.jsonl.gz',b''.join(compact(r).encode()+b'\n' for r in scores['rows']))
 write(out/'audit.json',replay)
 write(out/'q2-clock.json',orig['q2_synchronised_clock_v4'])
 def key(r):return (r['question'],compact(r['unit']),r['view'])
 old={key(r):r for r in orig['questions']['rows']}
 new={key(r):r for r in scores['rows']}
 assert len(old)==len(new)==len(scores['rows']) and old.keys()==new.keys()
 assert all({v for v in views if (q,u,v) in new}==set(views) for q,u,_ in new)
 labels=Counter()
 for k,r in sorted(new.items()):
  q,u,v=k
  labels[q,v,r['outcome']]+=1
  answers.append([slot,q,u,v,r['label'],r['outcome'],r['agreement'],compact(r['value']),compact(r['truth']),r['reason'],len(r['evidence'])])
  if q=='Q5':q5.append([slot,u,v,r['outcome'],compact(r['value'])])
  for fld in ('label','outcome','truth','value','agreement'):
   if old[k][fld]!=r[fld]:differences.append([slot,q,u,v,fld,compact(old[k][fld]),compact(r[fld])])
 for q in (f'Q{i}' for i in range(1,9)):
  for v in views:
   cnt={s:n for (a,b,s),n in labels.items() if (a,b)==(q,v)}
   counts.append([slot,q,v,sum(cnt.values()),*[cnt.pop(s,0) for s in ('correct','wrong','unknown','resolved','declared','not_applicable')]])
   assert not cnt,cnt
 fixture=read(base/'fixture.json');project=fixture['project']; readme=(dest.parent/'option_b/projects'/flow/'README.md').read_text()
 routes={p:s for paths in declarations(flow,readme,project).values() for p,s in paths.items()}
 opens=defaultdict(list)
 for o in ops:
  job=o.get('capture_job')
  if job and o['operation']=='open' and o.get('success') and o.get('path'):
   path=o['host_path'] if o.get('host_path') in routes else o['path']
   opens[job,_category(o,path,routes,project)].append(path)
 for (job,cat),paths in sorted(opens.items()):q5wide.append([slot,job,cat,len(paths),len(set(paths))])
 with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as t:
  def obj(m):return json.load(t.extractfile(m))
  outcome=obj('harness/journal/hermes-outcome.json')
  providers=Counter(str(obj(m)['status']) for m in t if '/wire-' in m.name and m.name.endswith('/response.json'))
  final=outcome.get('final_response')
  if isinstance(final,str): (out/'agent-final.txt').write_text(final+'\n')
 summary.append(dict(trial=slot,cohort=packet['cohort'],role='supplemental retry-policy test' if slot.endswith('91') else 'scheduled round',jobs=packet['jobs_submitted'],science=packet['task_success'],science_reason=read(base/'science.json').get('reason'),scored_rows=len(new),operations=len(ops),missing_edges=replay['missing_edges'],reader_sha256=sha(src),capture_tag=packet['capture_tag'],provider_statuses=providers,provider_attempt_limit=read(raw/'journal-loop-policy.json').get('api_max_retries',3),controller_completed=outcome.get('completed'),controller_failure_reason=outcome.get('failure_reason'),closure_complete=True))
table('answers.csv',['trial','question','unit_json','view','label','outcome','agreement','answer_json','truth_json','reason','evidence_count'],answers)
table('counts.csv',['trial','question','view','rows','correct','wrong','unknown','resolved','declared','not_applicable'],counts)
table('q5.csv',['trial','unit_json','view','outcome','answer_json'],q5)
table('q5-job-scope-v4.csv',['trial','job','category','named_successful_opens','distinct_paths'],q5wide)
table('witness-replay-differences.csv',['trial','question','unit_json','view','field','original_json','audit_json'],differences)
write(dest/'index.json',summary)
print([(r['trial'],r['scored_rows'],r['operations']) for r in summary])
