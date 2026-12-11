"""Summarize domain-specific inventory candidates without exporting account paths wholesale."""
import collections
import gzip
import json
from pathlib import Path
import re
import sys
import stat

rules = re.compile(r'(?:^|/)(?:reference\.json|scientific-fixture\.tar\.gz|controls\.pyz|isc_campaign[^/]*\.py|isc_scope_[^/]*\.py|hermes-pin\.json|ambit_campaign_receipt|check_noaa\.py|check_gr4j\.py|lammps_task_oracle\.py|fixture\.json)(?:$|/)',re.I)
for f in sorted(Path(sys.argv[1]).glob('*.jsonl.gz*')):
    count=0
    matches=collections.Counter()
    example={}
    closed=not f.name.endswith('.partial')
    try:
        with gzip.open(f,'rt') as stream:
            for line in stream:
                row=json.loads(line)
                count+=1
                path=row[0]
                if not stat.S_ISREG(row[2]) or not rules.search(path): continue
                key='/'.join(path.split('/')[:4])
                matches[key]+=1
                example.setdefault(key,path)
    except (EOFError, json.JSONDecodeError):
        if closed: raise
    print(json.dumps(dict(file=f.name,rows=count,closed=closed,matching_files=matches,examples=example)))
