"""Append-only operator record of independent actor acknowledgements and timing evidence."""
import hashlib
import json
import os
from pathlib import Path
import stat

SOURCES={'script-dispatch','script-return','actor','scheduler','operator-process','gate','auth-journal'}
def canonical(record):
    return json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

class Ledger:
    def __init__(self,path: Path):
        self.path=path
        self.last='0'*64
        self.n=0
        self.file=None

    def __enter__(self):
        st=self.path.parent.stat()
        if st.st_uid!=os.geteuid() or st.st_mode & 0o077:
            raise PermissionError('operator-only ledger directory required')
        fd=os.open(self.path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        self.file=os.fdopen(fd,'wb')
        return self

    def append(self,source: str, action: str, evidence: dict) -> int:
        if source not in SOURCES or not action or not evidence:
            raise ValueError('missing or unsupported truth source')
        self.n+=1
        data=dict(seq=self.n,previous=self.last,source=source,action=action,evidence=evidence)
        self.last=hashlib.sha256(canonical(data)).hexdigest()
        self.file.write(canonical(dict(data,digest=self.last))+b'\n')
        self.file.flush()
        os.fsync(self.file.fileno())
        return self.n

    def __exit__(self,kind,error,tb):
        self.file.close()
        if kind is None:self.path.chmod(0o400)

def read_sealed(path,expected_digest):
    if path.stat().st_mode & 0o222 or hashlib.sha256(path.read_bytes()).hexdigest()!=expected_digest:
        raise ValueError('unsealed ledger or digest mismatch')
    prev='0'*64
    rows=[]
    for n,line in enumerate(path.read_bytes().splitlines(),1):
        r=json.loads(line)
        digest=r.pop('digest')
        if r['seq']!=n or r['previous']!=prev or r['source'] not in SOURCES or hashlib.sha256(canonical(r)).hexdigest()!=digest:
            raise ValueError('invalid ledger record')
        rows.append(r);prev=digest
    return rows
