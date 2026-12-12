"""Summarize provider SSE fields and argument validity without exporting response text."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import tarfile

def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()

with tarfile.open(sys.argv[1]) as archive:
    def get(name):
        return json.load(archive.extractfile(name))
    names=archive.getnames()
    providers=defaultdict(list)
    for name in names:
        if '/provider-' in name and name.endswith('/request.json'):
            folder=name.rsplit('/',1)[0]
            providers[fingerprint(get(name))].append(folder)
    rows=[]
    for name in names:
        if '/wire-' not in name or not name.endswith('/response'):
            continue
        folder=name.rsplit('/',1)[0]
        request=get(folder+'/request')
        for field in ('stream','stream_options'):
            request.pop(field,None)
        matches=providers[fingerprint(request)]
        body=archive.extractfile(name).read()
        assert hashlib.sha256(body).hexdigest()==get(name+'.json')['sha256']
        chunks=[json.loads(line[5:]) for line in body.splitlines() if line.startswith(b'data:') and line[5:].strip()!=b'[DONE]']
        tools=defaultdict(str)
        finish=[]
        channels=[]
        for chunk in chunks:
            for choice in chunk.get('choices',[]):
                if choice.get('finish_reason'):
                    finish.append(choice['finish_reason'])
                for key,val in choice.get('delta',{}).items():
                    if val and key!='role':
                        channels.append(key)
                    if key=='tool_calls':
                        for call in val or []:
                            tools[call['index']]+=call.get('function',{}).get('arguments') or ''
        assert len(tools)==1 and len(finish)==1
        try:
            json.loads(next(iter(tools.values())))
            error=None
        except json.JSONDecodeError as exc:
            error=dict(message=exc.msg,position=exc.pos,characters=len(exc.doc))
        usage=next(c['usage'] for c in chunks if c.get('usage'))
        rows.append(dict(created=chunks[0]['created'],wire=folder,provider_matches=matches,
                         cap=request['max_tokens'],prompt=usage['prompt_tokens'],output=usage['completion_tokens'],
                         finish=finish[0],last_channel=channels[-1],argument_error=error))
    print(json.dumps(sorted(rows,key=lambda row:row['created']),indent=2))
