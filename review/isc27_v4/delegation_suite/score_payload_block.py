"""Score a saved scripted block using independently exported, call-indexed view answers."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from login_evaluation import VIEWS, score_files


def score_block(control, exports, out, operations=None):
    manifest=(control/'manifest.json').read_bytes()
    boundaries=(control/'public-boundaries.json').read_bytes()
    digest=hashlib.sha256(boundaries).hexdigest()
    calls=json.loads(manifest)['calls']
    rows=[]
    sources={}
    for view in VIEWS:
        path=exports/(view.replace('/','-')+'.json')
        if not path.exists():
            sources[view]=None
            continue
        raw=path.read_bytes()
        bundle=json.loads(raw)
        if bundle['public_boundaries_sha256']!=digest:
            raise ValueError(f'{view} belongs to a different block')
        if any(r['view']!=view or r['unit'][0] not in calls for r in bundle['rows'] if r['question']=='Q3'):
            raise ValueError(f'{view} includes a foreign prediction')
        rows.extend(bundle['rows'])
        sources[view]=hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        merged=Path(tmp)/'views.json'
        merged.write_text(json.dumps(rows,sort_keys=True))
        score_files(control/'manifest.json',control/'ledger.json',merged,out,operations)
    (out/'view-sources.json').write_text(json.dumps(dict(public_boundaries_sha256=digest,views=sources),indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('control','exports','output'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--operations',type=Path)
    args=parser.parse_args()
    score_block(args.control,args.exports,args.output,args.operations)
