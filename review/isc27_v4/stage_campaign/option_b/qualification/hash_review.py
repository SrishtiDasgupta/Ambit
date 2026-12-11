"""Look for other readable copies of known private study files, independent of names."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import pwd
import socket
import stat

def main():
    host=socket.gethostname()
    inventory=Path('/nfshome/ambit-account-postarchive-20261211')/(host+'.jsonl.gz')
    pins={int(size): names for size,names in json.loads(Path('/root/ambit-private-hashes.json').read_bytes()).items()}
    report=inventory.with_name(host+'.hash-review.json')
    uid=pwd.getpwnam('user_srishti')
    with gzip.open(inventory,'rt') as stream, report.open('x') as out:
        os.initgroups(uid.pw_name,uid.pw_gid)
        os.setgid(uid.pw_gid)
        os.setuid(uid.pw_uid)
        matches=[]
        examined=0
        errors=[]
        for line in stream:
            name,owner,mode,dev,ino,_=json.loads(line)
            if not stat.S_ISREG(mode) or name.startswith(('/sys/','/dev/','/proc/')): continue
            try:
                current=os.stat(name)
                if not stat.S_ISREG(current.st_mode) or current.st_size not in pins: continue
                fd=os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOCTTY)
                with os.fdopen(fd,'rb') as f:
                    actual=os.fstat(f.fileno())
                    if not stat.S_ISREG(actual.st_mode) or actual.st_size not in pins: continue
                    digest=hashlib.sha256(f.read(actual.st_size+1)).hexdigest()
                    examined+=1
                if digest in pins[actual.st_size]:
                    matches.append(dict(path=name,identity=pins[actual.st_size][digest],sha256=digest))
            except (FileNotFoundError,PermissionError,NotADirectoryError):
                continue
            except OSError as err:
                errors.append([name,err.errno])
        json.dump(dict(host=host,examined=examined,matches=matches,errors=errors),out)
        print(json.dumps(dict(host=host,examined=examined,matched=len(matches),errors=len(errors),
                              first=matches[:3])))
if __name__=='__main__': main()
