"""Recheck access to study-specific inventory candidates under the actual UID."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat

name_pattern = re.compile(r'(?:^|/)(?:reference\.json|scientific-fixture\.tar\.gz|controls\.pyz|isc_campaign[^/]*\.py|isc_scope_[^/]*\.py|hermes-pin\.json|ambit_campaign_receipt|check_noaa\.py|check_gr4j\.py|lammps_task_oracle\.py|fixture\.json|qualification-evidence\.tar\.gz|white-lion-(?:login|node\d+)-evidence\.tar\.gz)(?:$|/)',re.I)

def main():
    root=Path('/nfshome/ambit-account-postarchive-20261211')
    host=socket.gethostname()
    inventory=root/(host+'.jsonl.gz')
    if not inventory.exists(): inventory=inventory.with_suffix('.gz.partial')
    report=root/(host+'.review.json')
    uid=pwd.getpwnam('user_srishti')
    os.initgroups(uid.pw_name,uid.pw_gid)
    os.setresgid(uid.pw_gid,0,0)
    os.setresuid(uid.pw_uid,0,0)
    exposures={}
    count=0
    complete=not inventory.name.endswith('.partial')
    try:
        with gzip.open(inventory,'rt') as stream:
            for line in stream:
                path,_,mode,_,_,_=json.loads(line)
                count+=1
                if stat.S_ISREG(mode) and name_pattern.search(path) and os.access(path,os.R_OK):
                    key='/'.join(path.split('/')[:4])
                    row=exposures.setdefault(key,dict(count=0,example=path))
                    row['count']+=1
    except (EOFError,json.JSONDecodeError):
        if complete: raise
    value=dict(host=host,complete=complete,rows=count,matching_readable_files=sum(x['count'] for x in exposures.values()),
               locations=exposures)
    report.write_text(json.dumps(value))
    print(json.dumps({**value,'locations':list(exposures.items())[:12]}))

if __name__=='__main__': main()
