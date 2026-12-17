"""Aggregate recorded worker events from digest-checked final trial archives."""
import csv
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import tarfile

HERE = Path(__file__).resolve().parent
TEMP = HERE.parents[2]/'temp'
SUITE = HERE.parent/'delegation_suite/final/results'
load = lambda p: json.loads(p.read_bytes())


def populations():
    for path in sorted((HERE.parent/'final_lammps/all-slots').glob('h-v4-lammps-*/provenance.json')):
        if path.parent.name.endswith('-105'):  # excluded by exclusivity rule
            continue
        captures = load(path)['capture']
        tag = captures['white-lion-login-evidence.tar.gz']['scopes'][0]['scope']['subject']
        yield 'natural',path.parent.name,load(path.parent/'scheduler.json')['jobs'],TEMP/'final-lammps-dispatch/temp'/tag,{n:c['sha256'] for n,c in captures.items()}
    origins = {(int(r['repetition']),r['window']):r['collection_attempt'] for r in csv.DictReader((SUITE/'measured-window-origins.csv').open())}
    for rep in range(1,6):
        for window in 'ABCDEG':
            root = TEMP/('suite-g-qualification-66215928-rep-'+str(rep)) if window=='G' else TEMP/origins.get((rep,window),'suite-measured-fairness-48b35446')/f'repetition-{rep}'
            arm = root/'tagged'/window
            meta = load(arm/'realization.json')
            yield 'suite',f'{rep}-{window}',load(arm/'window.json')['jobs'],Path(meta['raw']),meta['archive_digests']


def count(population, trial, jobs, root, digests):
    found = {}
    for name,pin in digests.items():
        if 'node' not in name:
            continue
        archive = root/name
        if not archive.exists():
            continue
        with archive.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=pin:
                raise ValueError(f'archive hash mismatch {archive}')
        with tarfile.open(archive,'r|gz') as tar:
            first = tar.next()
            if first.name != 'qualification.json':
                raise ValueError(f'qualification member missing {archive}')
            qualification = json.load(tar.extractfile(first))
        for job,record in qualification['observed'].items():
            t = record.get('terminal') or {}
            streams = t.get('storage',{}).get('streams',{})
            if t.get('capture_lifecycle_complete') and t['storage']['archive_publication_complete_for_closed_streams'] and not t.get('collector_failures'):
                found[job,name.split('-evidence')[0]] = ({k:v['records_written'] for k,v in streams.items()},pin)
    for job in jobs:
        jid = job['job']
        nodes = job['nodes']
        if re.fullmatch(r'white-lion-node\d+', nodes):
            hosts = [nodes]
        else:
            match = re.fullmatch(r'white-lion-node\[([\d,-]+)\]', nodes)
            hosts = []
            if match:
                for part in match[1].split(','):
                    bounds = list(map(int,part.split('-')))
                    hosts.extend('white-lion-node'+str(n) for n in range(bounds[0],bounds[-1]+1))
        secs=int(job['elapsed_raw'] or 0)
        row=dict(population=population,trial=trial,job=jid,seconds=secs,hosts=hosts)
        sources=[found.get((jid,h)) for h in hosts]
        keys={'filesystem','process','success','network-connect','network-dns'}
        if secs>0 and sources and all(s and keys<=s[0].keys() for s in sources):
            sums={k:sum(s[0][k] for s in sources) for k in keys}
            row.update(archive_sha256=[s[1] for s in sources],records=sums,
                       rates=dict(file=sums['filesystem']/secs,process=(sums['process']+sums['success'])/secs,
                                  network=(sums['network-connect']+sums['network-dns'])/secs))
        else:
            row['excluded']='no positive Slurm elapsed time' if secs<=0 else 'worker set or complete archive counters unavailable'
        yield row


if __name__=='__main__':
    rows=[row for args in populations() for row in count(*args)]
    stats={}
    for pop in ['natural','suite']:
        usable=[r['rates'] for r in rows if r['population']==pop and 'rates' in r]
        stats[pop]=dict(jobs=len(usable),excluded=sum(r['population']==pop and 'excluded' in r for r in rows),
                        rates={k:dict(median=median([r[k] for r in usable]),max=max(r[k] for r in usable)) for k in ('file','process','network')} if usable else {})
    print(json.dumps(dict(summary=stats,jobs=rows),indent=2))
