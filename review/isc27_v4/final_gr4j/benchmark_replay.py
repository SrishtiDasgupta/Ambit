"""Measure a fresh process for each archived trial and verify its original output."""
import gzip
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

def one(directory, original):
    # Time the exact normalize invocation while leaving the release module untouched.
    import sealed_replay
    source=Path(sealed_replay.__file__).read_text()
    anchor="            decoded=normalize("
    assert source.count(anchor)==1
    source=source.replace(anchor,"            started=time.monotonic_ns()\n"+anchor)
    anchor="        project_answers(decoded"
    assert source.count(anchor)==1
    source=source.replace(anchor,"            measurement.update(composer_wall_ns=time.monotonic_ns()-started, composer_process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)\n"+anchor)
    measurement={}
    ns=dict(__name__='timed_replay',time=time,resource=resource,measurement=measurement)
    exec(compile(source,'sealed_replay.py','exec'),ns)
    ns['main'](directory)
    result=json.loads((directory/'ledger.json').read_bytes())[0]
    if result!=original:raise ValueError(('replay differs',original['slot'],result))
    (directory/'measurement.json').write_text(json.dumps(measurement))

def main():
    directory=Path(sys.argv[2])
    if sys.argv[1]=='one':
        return one(directory,json.loads((directory/'expected.json').read_bytes()))
    original=Path(sys.argv[3])
    plan=json.loads((original/'plan.json').read_bytes())
    ledger=json.loads((original/'ledger.json').read_bytes())
    assert [r['slot'] for r in ledger]==[r['slot'] for r in plan['captures']]
    measurements=[]
    with gzip.open(directory/'verdicts.jsonl.gz','wt') as out:
        for item,expected in zip(plan['captures'],ledger):
            slot=item['slot']
            # Extract the original verdicts separately from the benchmark.
            blob=(original/expected['output']).read_bytes()
            assert hashlib.sha256(blob).hexdigest()==expected['sha256']
            for row in json.loads(gzip.decompress(blob))['questions']['rows']:
                print(json.dumps({k:row[k] for k in ('question','unit','view','outcome','label','agreement')}|{'slot':slot}),file=out)
            target=directory/slot
            target.mkdir()
            (target/'plan.json').write_text(json.dumps(dict(plan,captures=[item])))
            (target/'expected.json').write_text(json.dumps(expected))
            subprocess.run(['/usr/bin/time','-v','-o',str(target/'time.txt'),sys.executable,'-B',__file__,'one',target],check=True)
            measurements.append(dict(slot=slot,sha256=expected['sha256'],**json.loads((target/'measurement.json').read_bytes())))
            (directory/'measurements.json').write_text(json.dumps(measurements,indent=2))

if __name__=='__main__':main()
