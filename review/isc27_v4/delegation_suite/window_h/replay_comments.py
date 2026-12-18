"""Replay the preserved qualification exports into a fresh output directory."""
import json
from pathlib import Path
import shutil
import sys
import zipfile

from run import HERE, REPO, finish_arm, parity_rows, write
from ledger import read_sealed
from record_tags import strip_injected_comment
from baseline_fairness import scheduler_comments
from verify_window import verify
from window_report import storage_samples


def read(path):
    return json.loads(path.read_bytes())


def inspect(sub):
    src = read(sub/'source.json')
    raw = REPO/'temp'/('isc-campaign-shell-'+src['tag'])
    out = REPO/src['workdir']
    with zipfile.ZipFile(raw/'controls.pyz') as bundle:
        plan = json.loads(bundle.read('public-plan.json'))
    reader = read(out/'reader.json')
    if reader['stop_events']:
        raise ValueError(reader['stop_events'])
    pins = {h+'-evidence.tar.gz': c['archive_sha256'] for h,c in reader['launcher_coverage'].items()}
    verify(raw, list(plan['calls'].values()), pins, storage_samples((sub/'storage.log').read_text()))
    ledger = read_sealed(out/'suite-ledger.jsonl',(sub/'suite-ledger.sha256').read_text().strip())
    fields = scheduler_comments(raw,read(sub/'comments.json'))
    registry = read(raw/'V5-comment/issued.json') if plan['tagged'] else {}
    scheduling = {}
    for role,call in plan['calls'].items():
        job = json.loads(next(r['evidence']['body'] for r in ledger if r['action']==role+'.ack'))['job']
        rows = next(r['evidence']['rows'] for r in ledger if r['action']==job+'.steps')
        jobrow = next(r['evidence'] for r in ledger if r['source']=='scheduler' and r['action']==job)
        comments = fields.get(job) or {''}
        if registry:
            expected = {token for token,creator in registry.items() if creator==call}
            from record_tags import comment_records
            observed = {r['token'] for field in comments for r in comment_records(job,field)}
            if len(expected)!=1 or observed!=expected:
                raise ValueError('comment tag and job disagree: '+job)
        scheduling[role] = dict(steps=sorted([row[0].removeprefix(job),*row[1:5]]
            for row in (line.split('|',10) for line in rows)),partition=jobrow['partition'],
            limit=jobrow['time_limit_raw'],user_comments=sorted({strip_injected_comment(c,registry) for c in comments}))
    return raw,out,plan,pins,scheduling


def replay(destination):
    q = HERE/'results/qualification'
    destination.mkdir()
    arms = {}
    for name in ('untagged','tagged'):
        original = q/name
        raw,out,plan,pins,scheduling = inspect(original)
        if name=='untagged':
            truth = read(original/'truth.json')
            seed = truth['challenge']
            rows = parity_rows(read(original/'matrix.json'),plan['calls'])
        else:
            if read(raw/'operator-plan.json')['seed_a']!=seed:
                raise ValueError('paired challenge mismatch')
            sub = destination/name
            shutil.copytree(original,sub)
            for path in sub.rglob('*'):
                if path.is_file() and path.name!='source.json' and path.read_bytes()!=(out/path.relative_to(sub)).read_bytes():
                    raise ValueError('retained export differs: '+str(path))
            rows = finish_arm(sub,out,raw,plan,seed,name)
        arms[name] = dict(rows=rows,scheduling=scheduling,archives=pins)
    for field in ('rows','scheduling'):
        if arms['untagged'][field]!=arms['tagged'][field]:
            raise ValueError('qualification parity failed: '+field)
    write(destination/'result.json',dict(passed=True,parity='passed',arms=arms))


if __name__=='__main__':
    replay(Path(sys.argv[1]))
