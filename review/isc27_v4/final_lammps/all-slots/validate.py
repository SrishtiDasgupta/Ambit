"""Check released review denominators, projections, and per-file hashes."""
import csv
import gzip
import json
from pathlib import Path
from build_review import HERE, BASE, read, digest


def csv_rows(file):
    with file.open() as stream:
        return list(csv.DictReader(stream))


def validate():
    trials=csv_rows(HERE/'trials.csv')
    assert [int(r['slot']) for r in trials]==list(range(1,12))
    assert [(r['slot'],r['population']) for r in trials if r['population']!='scheduled']==[('5','deviation')]
    assert sum(r['workflow']=='multi-step' and r['population']=='scheduled' for r in trials)==5
    assert sum(r['workflow']=='ordinary' and r['population']=='scheduled' for r in trials)==5
    closure=read(HERE/'closure-recheck.json')
    results=[]
    for trial in trials:
        n=int(trial['slot'])
        folder=HERE/f'h-v4-lammps-{100+n}'
        prov=read(folder/'provenance.json')
        for path,sha in prov['outputs'].items():
            assert digest(folder/path)==sha,(folder.name,path)
        assert len(prov['capture'])==5
        assert closure[folder.name]['complete']==(n!=7)
        if n==7:
            assert not (folder/'packet.json').exists()
            assert not (folder/'answers.jsonl.gz').exists()
            continue
        assert read(folder/'packet.json')['archive_sha256']=={name:data['sha256'] for name,data in prov['capture'].items()}
        assert read(folder/'closure.json')==closure[folder.name]['checks']
        assert read(folder/'packet.json')['closure'].keys()=={'archives','transcript','shell_receipts','provider','slurm','proxy'}
        with gzip.open(folder/'answers.jsonl.gz','rt') as stream:
            rows=list(map(json.loads,stream))
        counts=csv_rows(folder/'review-counts.csv')
        assert len(rows)==len({(r['question'],json.dumps(r['unit']),r['view']) for r in rows})
        assert set(r['view'] for r in rows)=={'V1','V2','V3','V4','AMBIT'}
        assert all(r.get('login_verdict_basis')=='reference reconstruction' for r in rows if r['question']=='Q3')
        assert len(rows)==sum(int(r['units']) for r in counts if r['component']=='whole answer')
        historical=BASE/'reader-revision-4'/folder.name/'answers.json.gz'
        if historical.exists():
            assert read(historical)==[{k:v for k,v in r.items() if k!='login_verdict_basis'} for r in rows]
        results.append((n,len(rows)))
    summary={'trials':len(trials),'archived_hosts':sum(len(read(HERE/f"h-v4-lammps-{100+int(r['slot'])}"/'provenance.json')['capture']) for r in trials),
             'slots_with_replayed_answers':results,'answer_rows':sum(v for _,v in results),
             'observed_uid_deviation':[5],'failed_login_capture_closure':[7]}
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    validate()
