"""Preserve each concurrent-dispatch gate sample, including gaps and unsuccessful controls."""
import hashlib
import json
from pathlib import Path
import sys


def record(directory, tag):
    samples = []
    sources = {}
    for number in range(1,5):
        host = f'white-lion-node{number}'
        path = directory/f'{tag}-gates-{host}.json'
        raw = path.read_bytes()
        sources[path.name] = hashlib.sha256(raw).hexdigest()
        for row in json.loads(raw)['receipts']:
            if row['host'] != host or row['finished_ns'] < row['started_ns']:
                raise ValueError(f'inconsistent gate in {path.name}')
            samples.append(dict(row,gate_seconds=(row['finished_ns']-row['started_ns'])/1e9))
    return dict(tag=tag,dispatcher='concurrent',clock='same-host boottime',sources=sources,samples=samples)


if __name__=='__main__':
    directory,tag,output=sys.argv[1:]
    with Path(output).open('x') as out:
        json.dump(record(Path(directory),tag),out,indent=2)
