"""One operator-side pass per unique sealed capture in the final populations."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

def load(path):
    return json.loads(path.read_bytes())

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):
            h.update(chunk)
    return h.hexdigest()

def main(directory):
    plan=load(directory/'plan.json')
    base=Path('/nfshome/ambit-final-releases/65c8bdfe5bbd1767d2f6a538f9a57040edcc763c')
    sys.path.insert(0,str(base))
    import src.ambit
    for folder,pins in plan['overlays']:
        for name,pin in pins.items():
            if digest(Path(folder)/name)!=pin:raise ValueError((folder,name))
        src.ambit.__path__.insert(0,folder)
        sys.path.insert(0,folder)
    from src.ambit.isc_campaign_v4_normalize import normalize
    from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
    from src.ambit.isc_q3_empty_execution import execution_witnesses, project_answers
    saved=set()
    rows=[]
    for item in plan['captures']:
        slot=item['slot']
        if slot in saved:raise ValueError('duplicate replay '+slot)
        saved.add(slot)
        root=Path('/nfshome/ambit-round1-sealed')/slot
        manifest=load(root/'manifest.json')
        archives={a['path']:a['sha256'] for a in manifest['archives']}
        for name,pin in archives.items():
            if digest(root/name)!=pin:raise ValueError((slot,name))
        journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl'
        fixture=load(root/'project.json') if (root/'project.json').exists() else {}
        custody=Path('/var/lib/ambit-option-b')
        if fixture.get('workload_sha256'):
            custody=Path('/var/lib/ambit-multistep-releases')/fixture['workload_sha256']
        dirs={j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1] for j in manifest['jobs']
              if (root/'scheduler'/(j+'.workdir')).is_file()}
        decoded=normalize(root,manifest,operator_journal=journal,checker_root=custody,submission_directories=dirs)
        project_answers(decoded['question_units'],execution_witnesses(decoded['calls'],load(root/'journal/hermes-outcome.json')['messages']))
        result=score([u for u in decoded['question_units'] if u['question'] in SCORED_QUESTIONS], questions=SCORED_QUESTIONS)
        dest=directory/(slot+'.json.gz')
        payload=dict(questions=result,job_graph=decoded['job_graph'],bindings=decoded['bindings'],source_failures=decoded['source_failures'])
        dest.write_bytes(gzip.compress(json.dumps(payload,sort_keys=True).encode(),mtime=0))
        rows.append(dict(**item,reader='73d4baa7',journal=digest(journal),manifest=digest(root/'manifest.json'),
                         archives=archives,output=dest.name,sha256=digest(dest),question_rows=len(result['rows']),
                         source_failures=decoded['source_failures']))
    (directory/'ledger.json').write_text(json.dumps(rows,indent=2))

if __name__=='__main__':main(Path(sys.argv[1]))
