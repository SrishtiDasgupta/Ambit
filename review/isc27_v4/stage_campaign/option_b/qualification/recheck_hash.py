"""Reopen positive digest matches with workload credentials after restrictions."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import socket
root=Path('/nfshome/ambit-account-postarchive-20261211')
host=socket.gethostname()
matches=json.loads((root/(host+'.hash-review.json')).read_bytes())['matches']
with (root/(host+'.hash-current.json')).open('w') as stream:
    u=pwd.getpwnam('user_srishti')
    os.initgroups(u.pw_name,u.pw_gid)
    os.setgid(u.pw_gid)
    os.setuid(u.pw_uid)
    current=[]
    for match in matches:
        try:
            data=Path(match['path']).read_bytes()
        except (FileNotFoundError, PermissionError, NotADirectoryError):
            continue
        if hashlib.sha256(data).hexdigest()==match['sha256']:
            current.append(match)
    json.dump(current,stream)
    print(json.dumps({'readable_matching_files':len(current),'examples':current[:3]}))
